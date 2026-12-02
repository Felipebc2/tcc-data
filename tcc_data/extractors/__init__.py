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


EXTRACTORS: dict[str, Callable[[Source, Path, datetime], list[FetchedFile]]] = {}


from . import dadosGov, directFile, powerBiPanel  # noqa: F401
