"""Chromium headless para paineis sem API (Selenium Manager resolve navegador e driver)."""
import time
from pathlib import Path

from selenium import webdriver

from tcc_data import USER_AGENT


def abrir_chromium(pasta_download: Path, headless: bool = True) -> "webdriver.Chrome":
    opcoes = webdriver.ChromeOptions()
    if headless:
        opcoes.add_argument("--headless=new")
    opcoes.add_argument(f"--user-agent={USER_AGENT}")
    opcoes.add_argument("--window-size=1600,1000")
    opcoes.add_argument("--lang=en-US")  # rotulos, datas e avisos do Power BI em formato previsivel
    opcoes.add_experimental_option("prefs", {
        "download.default_directory": str(Path(pasta_download).resolve()),
        "download.prompt_for_download": False,
        "intl.accept_languages": "en-US",
    })
    return webdriver.Chrome(options=opcoes)


def esperar_download(pasta: Path, timeout_s: int) -> Path:
    """Primeiro arquivo terminado (sem .crdownload/.tmp) que aparecer em `pasta`."""
    fim = time.monotonic() + timeout_s
    while time.monotonic() < fim:
        prontos = [p for p in Path(pasta).iterdir()
                   if p.is_file() and p.suffix not in (".crdownload", ".tmp")]
        if prontos and not any(Path(pasta).glob("*.crdownload")):
            return prontos[0]
        time.sleep(1)
    raise TimeoutError(f"nenhum download concluído em {pasta} após {timeout_s}s")
