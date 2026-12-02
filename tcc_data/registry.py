"""Append-only registry of the extractions (CSV) with SHA-256."""
import csv
import fcntl
import hashlib
from contextlib import contextmanager
from dataclasses import astuple, dataclass, fields
from pathlib import Path

# Recorded data: the header stays in Portuguese (documented in the thesis).
COLUMNS = (
    "extraido_em", "base", "orgao", "url", "arquivo", "tamanho_bytes",
    "sha256", "data_referencia", "modo", "execucao", "observacao",
)


@dataclass(frozen=True)
class Extraction:
    """One registry row; the fields follow COLUMNS in order (English names, same data)."""
    extractedAt: str  # extraido_em
    base: str  # base
    agency: str  # orgao
    url: str  # url
    file: str  # arquivo
    sizeBytes: int  # tamanho_bytes
    sha256: str  # sha256
    referenceDate: str  # data_referencia
    mode: str  # modo
    run: str  # execucao
    note: str  # observacao


assert len(fields(Extraction)) == len(COLUMNS)


def sha256File(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read(path: Path) -> list[Extraction]:
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [
            Extraction(*[int(r[c]) if c == "tamanho_bytes" else r[c] for c in COLUMNS])
            for r in csv.DictReader(f)
        ]


@contextmanager
def registryLock(registry: Path):
    """Exclusive lock (registro/.lock) shared by the three DAGs and the CLI.

    Serializes registry appends and the whole vault step; not reentrant: do not nest it."""
    with open(Path(registry).parent / ".lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield  # closing the file releases the lock


def append(path: Path, extraction: Extraction) -> None:
    path = Path(path)
    with registryLock(path):
        new = not path.exists()
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            if new:
                w.writerow(COLUMNS)
            w.writerow(astuple(extraction))


def hashInMonth(rows: list[Extraction], base: str, month: str, sha256: str) -> Extraction | None:
    for r in rows:
        if r.base == base and r.extractedAt[:7] == month and r.sha256 == sha256:
            return r
    return None
