"""Immutable snapshot paths."""
from datetime import datetime
from pathlib import Path


def snapshotDir(root: Path, agency: str, now: datetime) -> Path:
    return Path(root) / agency / now.strftime("%Y-%m")


def freePath(folder: Path, name: str, now: datetime) -> Path:
    target = Path(folder) / name
    if not target.exists():
        return target
    suffixes = "".join(target.suffixes)
    stem = target.name[: len(target.name) - len(suffixes)]
    base = f"{stem}_{now.strftime('%Y%m%dT%H%M%S')}"
    candidate = target.with_name(f"{base}{suffixes}")
    n = 2
    while candidate.exists():
        candidate = target.with_name(f"{base}_{n}{suffixes}")
        n += 1
    return candidate
