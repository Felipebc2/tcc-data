from dataclasses import dataclass
from pathlib import Path

import yaml

TYPES = {"directFile", "dadosGov", "powerBiPanel"}
KEYS = ("id", "agency", "type", "active", "vault", "params")


@dataclass(frozen=True)
class Source:
    id: str
    agency: str
    type: str
    active: bool
    vault: bool
    params: dict


def loadSources(path: Path) -> list[Source]:
    items = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("sources") or []
    sources, seen = [], set()
    for i, item in enumerate(items):
        name = item.get("id", f"index {i}")
        missing = [k for k in KEYS if k not in item]
        if missing:
            raise ValueError(f"source {name}: missing key(s): {', '.join(missing)}")
        if item["type"] not in TYPES:
            raise ValueError(f"source {name}: invalid type {item['type']!r}")
        if item["id"] in seen:
            raise ValueError(f"source {name}: duplicate id")
        seen.add(item["id"])
        sources.append(Source(**{k: item[k] for k in KEYS}))
    return sources
