"""Chromium headless para paineis sem API."""
import os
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
    # no container: Chromium e chromedriver do Debian; fora dele, o Selenium Manager resolve
    if os.environ.get("TCC_CHROME_BIN"):
        opcoes.binary_location = os.environ["TCC_CHROME_BIN"]
    if os.environ.get("TCC_CHROME_NO_SANDBOX") == "1":  # so na imagem Docker
        opcoes.add_argument("--no-sandbox")
    driver = os.environ.get("TCC_CHROMEDRIVER")
    servico = webdriver.ChromeService(executable_path=driver) if driver else None
    return webdriver.Chrome(options=opcoes, service=servico)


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
