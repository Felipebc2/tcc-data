"""Extractors registered by type: extract(source, tmpDir, now) -> list[FetchedFile]."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tcc_data.sources import Source


@dataclass
class FetchedFile:
    path: Path
    url: str
    referenceDate: str = ""
    note: str = ""


class ExtractionFailed(Exception):
    pass


def download(response, target: Path) -> None:
    """Streams an open response to `target`; a partial file is removed if anything fails."""
    try:
        with open(target, "wb") as f:
            f.writelines(response.iter_content(1 << 20))
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def waitFor(d, condition, step: str, label: str, seconds: int):
    """WebDriverWait that turns a timeout into ExtractionFailed naming the step."""
    from selenium.common.exceptions import (
        StaleElementReferenceException,
        TimeoutException,
    )
    from selenium.webdriver.support.ui import WebDriverWait

    try:
        return WebDriverWait(d, seconds, poll_frequency=1,
                             ignored_exceptions=[StaleElementReferenceException]).until(condition)
    except TimeoutException as e:
        raise ExtractionFailed(f"{label}: timed out at '{step}'") from e


EXTRACTORS: dict[str, Callable[[Source, Path, datetime], list[FetchedFile]]] = {}


from . import dadosGov, directFile, powerBiPanel  # noqa: F401
