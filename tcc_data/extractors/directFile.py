"""Dated ZIP files in CGU's repository (replaces Datasets/baixar.sh)."""
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

import requests

from tcc_data import USER_AGENT
from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile, download

PAUSE_S = 2
TIMEOUT = 60


def probe(urlTemplate, params, now, days):
    """Most recent date (YYYYMMDD, url) whose file exists (200/206), or None. Missing dates answer 403."""
    for i in range(days + 1):
        if i:
            time.sleep(PAUSE_S)
        date = (now - timedelta(days=i)).strftime("%Y%m%d")
        url = urlTemplate.format(**{**params, "date": date})
        r = requests.get(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
                         timeout=TIMEOUT, stream=True)
        r.close()
        if r.status_code in (200, 206):
            return date, url
    return None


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
        download(r, target)
    try:
        files = _extractZip(target, folder)
    except zipfile.BadZipFile as e:
        raise ExtractionFailed(f"{source.id}: invalid ZIP ({e})") from e
    ref = f"{date[:4]}-{date[4:6]}-{date[6:]}"
    return [FetchedFile(c, url, ref) for c in [target, *files]]


EXTRACTORS["directFile"] = extract
