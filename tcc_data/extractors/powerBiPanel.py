"""Export of a Power BI panel table (CGU's Painel Correição em Dados) via Selenium.

Power BI has no public API for the embedded report: the extractor repeats the author's clicks
(Iniciar -> tab -> agency filter -> visual menu -> Export data -> .xlsx).
"""
import re
import time
import warnings
from collections import deque
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tcc_data.browser import openChromium, waitForDownload
from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile

# Selectors checked on 02/12/2026 (Chrome 158 headless, --lang=en-US).
IFRAME = "iframe[src*='app.powerbi.com']"
NAVIGATION = '[aria-label^="Page navigation"]'  # page buttons; the text is the tab name in upper case
VISUAL = ".visualContainer"
AGENCY_SLICER = '.slicer-dropdown-menu[aria-label="Descrição Ministério"]'  # "MINISTÉRIO/SECRETARIA"
SLICER_POPUP = ".slicer-dropdown-popup"
SLICER_SEARCH = "input.searchInput"
SLICER_ITEM = ".slicerItemContainer"
MORE_OPTIONS = "[data-testid=visual-more-options-btn]"
EXPORT = '[data-testid="pbimenu-item.Export data"]'
CONFIRM = "[role=dialog] [data-testid=export-btn]"  # default: "Data with current layout", .xlsx
REFERENCE_DAY = re.compile(r"Dia de refer[êe]ncia\s*>>\s*(\d{1,2})/(\d{1,2})/(\d{4})")  # M/D/YYYY
TRUNCATED_WARNING = "Exported data exceeded the allowed volume"

WAIT_S = 90
DOWNLOAD_S = 300


def footer(xlsx: Path) -> str:
    """Text of the last 20 rows of each sheet (where Power BI puts filters and warnings)."""
    with warnings.catch_warnings():  # Power BI's XLSX has no default style
        warnings.simplefilter("ignore", UserWarning)
        wb = load_workbook(xlsx, read_only=True)
    try:
        return "\n".join(str(c) for ws in wb.worksheets
                         for row in deque(ws.iter_rows(values_only=True), maxlen=20)
                         for c in row if c is not None)
    finally:
        wb.close()


def truncatedExport(xlsx: Path) -> bool:
    return TRUNCATED_WARNING in footer(xlsx)


def referenceDay(text: str) -> str:
    m = REFERENCE_DAY.search(text)
    if not m:
        return ""
    month, day, year = (int(g) for g in m.groups())
    try:
        return datetime(year, month, day).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _wait(d, condition, step):
    try:
        return WebDriverWait(d, WAIT_S, poll_frequency=1,
                             ignored_exceptions=[StaleElementReferenceException]).until(condition)
    except TimeoutException as e:
        raise ExtractionFailed(f"panel: timed out at '{step}'") from e


def _click(d, element):
    ActionChains(d).move_to_element(element).click().perform()


def _text(e):
    return (e.get_attribute("textContent") or "").strip()


def _goToTab(d, tab):
    def button(d):
        return next((b for b in d.find_elements(By.CSS_SELECTOR, NAVIGATION)
                     if _text(b).endswith(tab.upper())), None)
    # cover page: a single navigation button (INICIAR), with no text
    _wait(d, lambda d: d.find_elements(By.CSS_SELECTOR, NAVIGATION), "cover")
    if not button(d):
        _click(d, d.find_element(By.CSS_SELECTOR, NAVIGATION))
    _click(d, _wait(d, button, f"tab {tab}"))


def _filterAgency(d, agency):
    menu = _wait(d, lambda d: d.find_element(By.CSS_SELECTOR, AGENCY_SLICER), "agency filter")
    _click(d, menu)
    popup = _wait(d, lambda d: next((p for p in d.find_elements(By.CSS_SELECTOR, SLICER_POPUP)
                                     if p.is_displayed()), None), "filter list")
    popup.find_element(By.CSS_SELECTOR, SLICER_SEARCH).send_keys(agency)
    item = _wait(d, lambda d: next((i for i in popup.find_elements(By.CSS_SELECTOR, SLICER_ITEM)
                                    if i.get_attribute("title") == agency), None),
                 f"item {agency!r} in the filter")
    item.click()
    _wait(d, lambda d: item.get_attribute("aria-checked") == "true", "filter selection")
    _click(d, menu)  # closes the list
    _wait(d, lambda d: d.find_element(By.CSS_SELECTOR, AGENCY_SLICER).text == agency,
          "filter applied")


def _table(d, title):
    """The title is a text box; the table is the first large visual right below it."""
    visuals = d.find_elements(By.CSS_SELECTOR, VISUAL)
    box = next((v for v in visuals if _text(v).casefold().endswith(title.casefold())), None)
    if not box:
        return None
    below = [v for v in visuals if v.rect["y"] > box.rect["y"] + 10 and v.rect["height"] > 200]
    return min(below, key=lambda v: v.rect["y"], default=None)


def _export(d, title):
    table = _wait(d, lambda d: _table(d, title), f"table {title!r}")
    ActionChains(d).move_to_element(table).perform()
    host = table.find_element(By.XPATH, "./ancestor::visual-container[1]")
    _click(d, _wait(d, lambda d: host.find_element(By.CSS_SELECTOR, MORE_OPTIONS), "menu (…)"))
    _wait(d, lambda d: d.find_element(By.CSS_SELECTOR, EXPORT), "Export data").click()
    _wait(d, lambda d: d.find_element(By.CSS_SELECTOR, CONFIRM), "Export button").click()


def extract(source, folder: Path, now: datetime):
    p = source.params
    d = openChromium(folder)
    try:
        d.set_window_size(1600, 4000)  # tables off screen are not rendered
        d.get(p["url"])
        d.switch_to.frame(_wait(d, lambda d: d.find_element(By.CSS_SELECTOR, IFRAME), "iframe"))
        _goToTab(d, p["tab"])
        _filterAgency(d, p["agencyFilter"])
        time.sleep(5)  # ponytail: the table redraws after the filter with no DOM signal; the footer checks it
        ref = referenceDay(d.find_element(By.TAG_NAME, "body").get_attribute("textContent"))
        _export(d, p["table"])
        try:
            downloaded = waitForDownload(folder, DOWNLOAD_S)
        except TimeoutError as e:
            raise ExtractionFailed(f"{source.id}: {e}") from e
    except WebDriverException as e:
        raise ExtractionFailed(f"{source.id}: browser failed ({e.msg})") from e
    finally:
        d.quit()
    target = downloaded.rename(folder / p["fileName"])
    return [FetchedFile(target, p["url"], ref, checkExport(target, p["agencyFilter"], source.id))]


def checkExport(xlsx: Path, agency: str, sourceId: str) -> str:
    """Registry note for an export: refuses one without the agency filter, flags truncation."""
    filters = footer(xlsx)
    # " is <agency>" only exists in Power BI's "Applied filters" line; the data rows of the footer
    # window also carry the agency name, so the bare name would pass an unfiltered export
    if f" is {agency}" not in filters:
        raise ExtractionFailed(f"{sourceId}: the filter {agency!r} is not in the footer")
    return "truncado" if TRUNCATED_WARNING in filters else ""


EXTRACTORS["powerBiPanel"] = extract
