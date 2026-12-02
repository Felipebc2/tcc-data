"""Extraction flow of one source: temporary -> hash -> immutable snapshot -> registry."""
import shutil
from datetime import datetime
from pathlib import Path

from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile  # noqa: F401
from tcc_data.registry import Extraction, append, hashInMonth, read, sha256File
from tcc_data.snapshot import freePath, snapshotDir
from tcc_data.sources import Source


def runSource(
    source: Source, root: Path, registry: Path, runId: str, now: datetime
) -> list[Extraction]:
    if source.type not in EXTRACTORS:
        raise ExtractionFailed(f"no extractor registered for type {source.type!r}")
    root = Path(root)
    tmp = root / ".tmp" / source.id
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        fetched = EXTRACTORS[source.type](source, tmp, now)
        folder = snapshotDir(root, source.agency, now)
        # ponytail: read outside the lock; safe while each base belongs to one DAG only,
        # lock the whole read-check-append if two DAGs ever share a base
        rows = read(registry)
        month = now.strftime("%Y-%m")
        # the registry as read before this run: the several files of one run do not count
        alreadyThisMonth = any(r.base == source.id and r.extractedAt[:7] == month for r in rows)
        newRows = []
        for f in fetched:
            sha = sha256File(f.path)
            note = f.note
            same = hashInMonth(rows + newRows, source.id, month, sha)
            if same:
                file, size = same.file, same.sizeBytes
                note = f"{note}; sem mudança" if note else "sem mudança"
            else:
                size = f.path.stat().st_size
                rel = f.path.relative_to(tmp)
                target = freePath(folder, rel.as_posix(), now)
                if alreadyThisMonth or target != folder / rel:
                    note = f"{note}; extração adicional" if note else "extração adicional"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(f.path, target)
                file = target.relative_to(root).as_posix()
            newRows.append(Extraction(
                now.isoformat(), source.id, source.agency, f.url, file, size,
                sha, f.referenceDate, "automatico", runId, note,
            ))
        for row in newRows:
            append(registry, row)
        return newRows
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
