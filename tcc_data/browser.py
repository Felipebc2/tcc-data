"""Chromium (headless unless TCC_SHOW_BROWSER=1) for panels without an API."""
import os
import time
from pathlib import Path

from selenium import webdriver

from tcc_data import USER_AGENT


def openChromium(downloadDir: Path, headless: bool = True) -> "webdriver.Chrome":
    options = webdriver.ChromeOptions()
    if headless and os.environ.get("TCC_SHOW_BROWSER") != "1":  # 1 = watch it run (needs a display)
        options.add_argument("--headless=new")
    options.add_argument(f"--user-agent={USER_AGENT}")
    options.add_argument("--window-size=1600,1000")
    options.add_argument("--lang=en-US")  # Power BI labels, dates and warnings in a predictable format
    options.add_experimental_option("prefs", {
        "download.default_directory": str(Path(downloadDir).resolve()),
        "download.prompt_for_download": False,
        "intl.accept_languages": "en-US",
    })
    # in the container: Debian's Chromium and chromedriver; outside it, Selenium Manager resolves them
    if os.environ.get("TCC_CHROME_BIN"):
        options.binary_location = os.environ["TCC_CHROME_BIN"]
    if os.environ.get("TCC_CHROME_NO_SANDBOX") == "1":  # only in the Docker image
        options.add_argument("--no-sandbox")
    driver = os.environ.get("TCC_CHROMEDRIVER")
    service = webdriver.ChromeService(executable_path=driver) if driver else None
    return webdriver.Chrome(options=options, service=service)


def waitForDownload(folder: Path, timeoutS: int) -> Path:
    """First finished file (no .crdownload/.tmp) that shows up in `folder`."""
    end = time.monotonic() + timeoutS
    while time.monotonic() < end:
        ready = [p for p in Path(folder).iterdir()
                 if p.is_file() and p.suffix not in (".crdownload", ".tmp")]
        if ready and not any(Path(folder).glob("*.crdownload")):
            return ready[0]
        time.sleep(1)
    raise TimeoutError(f"no download finished in {folder} after {timeoutS}s")
