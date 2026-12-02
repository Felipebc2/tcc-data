"""Resource of a dados.gov.br dataset (FNDE's PNAE).

0. Direct address of the FNDE artifact (param `fndeProduct`), the same one the "Exportar
   artefato" button calls; it is not documented (author's decision, 02/12/2026).
1. The portal's API with DADOS_GOV_API_KEY (environment variable).
2. Plan B, without a key or without the file through the API: the dataset's public page in
   headless Chromium, no login. The FNDE resource opens the Plataforma Antonieta de Barros, where
   "Exportar artefato" downloads the file.
"""
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import requests
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tcc_data import USER_AGENT
from tcc_data.browser import openChromium, waitForDownload
from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile

API = "https://dados.gov.br/dados/api/publico/conjuntos-dados"
PAGE = "https://dados.gov.br/dados/conjuntos-dados/{slug}"
TIMEOUT = 60
ARTIFACT = "https://www.fnde.gov.br/plataforma-antonieta-de-barros-api/products/data-products/{id}/artifact"

# Selectors checked on 02/12/2026.
RESOURCE_BUTTON = "#btnDownloadUrl"  # "Acessar o recurso": opens the resource link with window.open
RESOURCE_TITLE = "./ancestor::div[.//h4][1]//h4"  # title of the button's card
EXPORT = 'button[aria-label="Exportar artefato"]'  # Plataforma Antonieta de Barros (FNDE)
UPDATED = "[data-testid=artifact-updatedAt]"  # "Arquivo atualizado em: 08/04/2026 - 15:51:46"
WAIT_S = 60
DOWNLOAD_S = 300


def _words(text):
    noAccents = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", noAccents.lower())


def slug(name):
    return "-".join(_words(name))


def matches(target, *texts):
    """Every word of `target` appears in the texts ("A_B_C" matches the title "A, B e C")."""
    return set(_words(target)) <= set(_words(" ".join(t or "" for t in texts)))


def isoDate(text):
    if m := re.search(r"(\d{4})-(\d{2})-(\d{2})", text or ""):
        return "-".join(m.groups())
    if m := re.search(r"(\d{2})/(\d{2})/(\d{4})", text or ""):
        return f"{m[3]}-{m[2]}-{m[1]}"
    return ""


class _NoFile(Exception):
    pass


def _viaApi(source, folder, key):
    p = source.params
    h = {"User-Agent": USER_AGENT, "chave-api-dados-abertos": key}
    r = requests.get(API, params={"nomeConjuntoDados": p["datasetName"], "pagina": 1},
                     headers=h, timeout=TIMEOUT)
    r.raise_for_status()
    dataset = next((c for c in r.json() if c.get("title") == p["datasetName"]), None)
    if not dataset:
        raise _NoFile(f"dataset {p['datasetName']!r} not found")
    r = requests.get(f"{API}/{dataset['id']}", headers=h, timeout=TIMEOUT)
    r.raise_for_status()
    resource = next((x for x in r.json().get("recursos") or []
                     if matches(p["resourceContains"], x.get("titulo"), x.get("link"), x.get("nomeArquivo"))),
                    None)
    if not resource or not resource.get("link"):
        raise _NoFile(f"resource {p['resourceContains']!r} not found")
    link = resource["link"]
    name = PurePosixPath(resource.get("nomeArquivo") or link.split("?")[0]).name
    if not name:
        raise _NoFile(f"resource without a file name: {link}")
    target = folder / name
    # the key stays at dados.gov.br: the file is on another host
    with requests.get(link, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if r.headers.get("Content-Type", "").startswith("text/html"):
            raise _NoFile(f"the resource link is a page, not the file: {link}")
        try:
            with open(target, "wb") as f:
                f.writelines(r.iter_content(1 << 20))
        except BaseException:
            target.unlink(missing_ok=True)  # plan B expects the folder empty
            raise
    return [FetchedFile(target, link, isoDate(resource.get("dataUltimaAtualizacaoArquivo")))]


def _viaDirect(source, folder):
    url = ARTIFACT.format(id=source.params["fndeProduct"])
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if r.headers.get("Content-Type", "").startswith("text/html"):
            raise _NoFile("the address returned a page, not the file")
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("Content-Disposition", ""))
        name = PurePosixPath(unquote(m[1]).replace("\\", "/")).name if m else ""
        if name in ("", ".", ".."):
            raise _NoFile("response without a file name")
        if not matches(source.params["resourceContains"], name):
            raise _NoFile(f"would download {name!r}, expected {source.params['resourceContains']!r}")
        target = folder / name
        try:
            with open(target, "wb") as f:
                f.writelines(r.iter_content(1 << 20))
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    # the date of the metadata endpoint (artifact.updatedAt) differs from the page's "Arquivo atualizado em"
    return [FetchedFile(target, url, "", "via endereço direto do FNDE (não documentado)")]


def _wait(d, condition, step):
    try:
        return WebDriverWait(d, WAIT_S, poll_frequency=1).until(condition)
    except TimeoutException as e:
        raise ExtractionFailed(f"public page: timed out at '{step}'") from e


def _planB(source, folder: Path):
    p = source.params
    target = p["resourceContains"]
    d = openChromium(folder)
    try:
        d.get(PAGE.format(slug=slug(p["datasetName"])))
        buttons = _wait(d, lambda d: d.find_elements(By.CSS_SELECTOR, RESOURCE_BUTTON), "resources")
        # the list sits in a closed accordion: textContent instead of .text, click through JS
        button = next((b for b in buttons if matches(target, b.find_element(By.XPATH, RESOURCE_TITLE)
                                                     .get_attribute("textContent"))), None)
        if not button:
            raise ExtractionFailed(f"public page: no resource with {target!r}")
        # the button calls window.open; capture the link without opening a tab (only the chosen resource is clicked)
        d.execute_script("window.__links = []; window.open = u => { window.__links.push(String(u)); };")
        d.execute_script("arguments[0].click()", button)
        link = _wait(d, lambda d: d.execute_script("return window.__links[0]"), "resource link")
        d.get(link)
        button = _wait(d, lambda d: d.find_element(By.CSS_SELECTOR, EXPORT), "Exportar artefato")
        try:  # the date arrives after the button ("Arquivo atualizado em: -"); without it, go on undated
            ref = WebDriverWait(d, 15, poll_frequency=1).until(
                lambda d: isoDate(d.find_element(By.CSS_SELECTOR, UPDATED).text))
        except TimeoutException:
            ref = ""
        before = d.execute_script("return performance.getEntriesByType('resource').length")
        button.click()
        try:
            downloaded = waitForDownload(folder, DOWNLOAD_S)
        except TimeoutError as e:
            raise ExtractionFailed(f"public page: {e}") from e
        newEntries = d.execute_script("return performance.getEntriesByType('resource').map(e => e.name)")
        url = next((u for u in reversed(newEntries[before:]) if u.endswith("/artifact")), link)
    except WebDriverException as e:
        raise ExtractionFailed(f"public page: browser failed ({e.msg})") from e
    finally:
        d.quit()
    if not matches(target, downloaded.name):
        raise ExtractionFailed(f"public page: downloaded {downloaded.name!r}, expected {target!r}")
    return [FetchedFile(downloaded, url, ref)]


def _reason(e: Exception) -> str:
    """Only the class and the status: the requests message may carry the header with the key."""
    if isinstance(e, _NoFile):
        return str(e)
    status = getattr(getattr(e, "response", None), "status_code", None)
    return f"{type(e).__name__} {status}" if status else type(e).__name__


def extract(source, folder: Path, now: datetime):
    reasons = []
    if source.params.get("fndeProduct"):
        try:
            return _viaDirect(source, folder)
        except (requests.RequestException, _NoFile) as e:
            reasons.append(f"direct: {_reason(e)}")
    key = (os.environ.get("DADOS_GOV_API_KEY") or "").strip()
    if key:
        try:
            return _viaApi(source, folder, key)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError, _NoFile) as e:
            reasons.append(f"API: {_reason(e)}")
    else:
        reasons.append("no DADOS_GOV_API_KEY")
    reason = "; ".join(reasons)
    try:
        fetched = _planB(source, folder)
    except ExtractionFailed as e:
        raise ExtractionFailed(f"{source.id}: {reason}; plan B: {e}") from e
    if key or len(reasons) > 1:
        print(f"{source.id}: {reason}; plan B succeeded", file=sys.stderr)
    for f in fetched:
        f.note = "via página pública"
    return fetched


EXTRACTORS["dadosGov"] = extract
