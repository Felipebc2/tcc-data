"""Dated ZIP files in CGU's repository (replaces Datasets/baixar.sh)."""
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

import requests

from tcc_data import USER_AGENT
from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile

PAUSE_S = 2
TIMEOUT = 60


# Patterns are data values of inventario/candidatas_cgu.yaml (daily, monthly, yearly).
_FORMATS = {"diario": "%Y%m%d", "mensal": "%Y%m", "anual": "%Y"}


def _previousDate(now, pattern, i):
    if pattern == "diario":
        return now - timedelta(days=i)
    if pattern == "mensal":
        m = now.year * 12 + now.month - 1 - i
        return now.replace(year=m // 12, month=m % 12 + 1, day=1)
    return now.replace(year=now.year - i, month=1, day=1)


class ProbeError(Exception):
    def __init__(self, reason, url):
        super().__init__(reason)
        self.url = url


def probeWithSize(urlTemplate, params, now, upTo, pattern="diario", strict=False):
    """Like probe, but returns (date, url, sizeBytes|None); `upTo` in days/months/years.

    strict: status outside 200/206/403 and network failures raise ProbeError."""
    for i in range(upTo + 1):
        if i:
            time.sleep(PAUSE_S)
        date = _previousDate(now, pattern, i).strftime(_FORMATS[pattern])
        url = urlTemplate.format(**{**params, "date": date})
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
                             timeout=TIMEOUT, stream=True)
        except requests.RequestException as e:
            if strict:
                raise ProbeError(type(e).__name__, url) from e
            raise
        r.close()
        if strict and r.status_code not in (200, 206, 403):
            raise ProbeError(str(r.status_code), url)
        if r.status_code in (200, 206):
            total = r.headers.get("Content-Range", "").rpartition("/")[2]
            return date, url, int(total) if total.isdigit() else None
    return None


def probe(urlTemplate, params, now, days):
    """Most recent date (YYYYMMDD, url) whose file exists (200/206), or None."""
    found = probeWithSize(urlTemplate, params, now, days)
    return found[:2] if found else None


def _extractZip(path, folder):
    with zipfile.ZipFile(path) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        for m in members:
            name = m.filename
            if (PurePosixPath(name).is_absolute() or PureWindowsPath(name).is_absolute()
                    or ".." in PurePosixPath(name.replace("\\", "/")).parts):
                raise ExtractionFailed(f"ZIP with unsafe path: {name}")
        z.extractall(folder, members=members)
    return [folder / m.filename for m in members]


def extract(source, folder, now: datetime):
    p = source.params
    found = probe(p["url"], p, now, p["probeDays"])
    if not found:
        raise ExtractionFailed(f"{source.id}: no file in the last {p['probeDays']} days")
    date, url = found
    time.sleep(PAUSE_S)
    target = folder / "zip" / url.rsplit("/", 1)[1]
    target.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        with open(target, "wb") as f:
            f.writelines(r.iter_content(1 << 20))
    try:
        files = _extractZip(target, folder)
    except zipfile.BadZipFile as e:
        raise ExtractionFailed(f"{source.id}: invalid ZIP ({e})") from e
    ref = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    return [FetchedFile(c, url, ref) for c in [target, *files]]


EXTRACTORS["directFile"] = extract
