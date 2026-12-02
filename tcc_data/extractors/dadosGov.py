"""Resource of a dados.gov.br dataset (FNDE's PNAE).

0. Direct address of the FNDE artifact (param `fndeProduct`), the same one the "Exportar
   artefato" button calls; it is not documented (project decision, 02/12/2026).
1. The portal's API with DATA_GOV_API_KEY (environment variable).
2. Plan B, without a key or without the file through the API: the dataset's public page in
   headless Chromium, no login. The FNDE resource opens the Plataforma Antonieta de Barros, where
   "Exportar artefato" downloads the file.

With a key, the API is checked on every extraction, whatever route delivers the file, and the
outcome goes to the registry note: a monthly measurement of whether the official API delivers the
data (on 02/12/2026 its resource link was an HTML page, not the file).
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
from tcc_data.extractors import (
    EXTRACTORS,
    ExtractionFailed,
    FetchedFile,
    download,
    waitFor,
)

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
# registry notes (data, kept in Portuguese)
API_DELIVERS = "API do dados.gov.br: entrega o arquivo"
API_PAGE = "API do dados.gov.br: link é página, não o arquivo"
API_ERRORS = (requests.RequestException, ValueError, KeyError, TypeError, AttributeError)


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


def _apiResource(source, key):
    """(link, file name, reference date) of the resource, found through the API."""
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
    return link, name, isoDate(resource.get("dataUltimaAtualizacaoArquivo"))


def _isPage(r):
    return r.headers.get("Content-Type", "").startswith("text/html")


def _apiCheck(source, key) -> str:
    """Registry note on whether the API delivers the file (downloads nothing)."""
    try:
        link, _, _ = _apiResource(source, key)
        # the key stays at dados.gov.br: the file is on another host
        with requests.get(link, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
            r.raise_for_status()
            return API_PAGE if _isPage(r) else API_DELIVERS
    except (*API_ERRORS, _NoFile) as e:
        return f"API do dados.gov.br: falhou ({_reason(e)})"


def _viaApi(source, folder, key):
    link, name, ref = _apiResource(source, key)
    target = folder / name
    with requests.get(link, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if _isPage(r):
            raise _NoFile(f"the resource link is a page, not the file: {link}")
        download(r, target)  # a partial file is removed: plan B expects the folder empty
    return [FetchedFile(target, link, ref)]


def _viaDirect(source, folder):
    url = ARTIFACT.format(id=source.params["fndeProduct"])
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if _isPage(r):
            raise _NoFile("the address returned a page, not the file")
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("Content-Disposition", ""))
        name = PurePosixPath(unquote(m[1]).replace("\\", "/")).name if m else ""
        if name in ("", ".", ".."):
            raise _NoFile("response without a file name")
        if not matches(source.params["resourceContains"], name):
            raise _NoFile(f"would download {name!r}, expected {source.params['resourceContains']!r}")
        target = folder / name
        download(r, target)
    # the date of the metadata endpoint (artifact.updatedAt) differs from the page's "Arquivo atualizado em"
    return [FetchedFile(target, url, "", "via endereço direto do FNDE (não documentado)")]


def _wait(d, condition, step):
    return waitFor(d, condition, step, "public page", WAIT_S)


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
    key = (os.environ.get("DATA_GOV_API_KEY") or "").strip()
    api = _apiCheck(source, key) if key else ""
    reasons, fetched = [], None
    if source.params.get("fndeProduct"):
        try:
            fetched = _viaDirect(source, folder)
        except (requests.RequestException, _NoFile) as e:
            reasons.append(f"direct: {_reason(e)}")
    if not fetched and api == API_DELIVERS:
        try:
            fetched = _viaApi(source, folder, key)
        except (*API_ERRORS, _NoFile) as e:
            reasons.append(f"API: {_reason(e)}")
    if not fetched:
        reasons.append(api if key and api != API_DELIVERS else "" if key else "no DATA_GOV_API_KEY")
        reason = "; ".join(r for r in reasons if r)
        try:
            fetched = _planB(source, folder)
        except ExtractionFailed as e:
            raise ExtractionFailed(f"{source.id}: {reason}; plan B: {e}") from e
        if key or len(reasons) > 1:
            print(f"{source.id}: {reason}; plan B succeeded", file=sys.stderr)
        for f in fetched:
            f.note = "via página pública"
    for f in fetched if api else []:
        f.note = f"{f.note}; {api}" if f.note else api
    return fetched


EXTRACTORS["dadosGov"] = extract
