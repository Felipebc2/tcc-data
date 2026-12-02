import io
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import responses

from tcc_data.extractors import ExtractionFailed, directFile
from tcc_data.sources import Source

NOW = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/{dataset}/{date}_{suffix}.zip"
SOURCE = Source("cnep", "cgu", "directFile", True, True,
                {"dataset": "cnep", "suffix": "CNEP", "url": URL, "probeDays": 3})


@pytest.fixture(autouse=True)
def noPause(monkeypatch):
    monkeypatch.setattr(directFile, "PAUSE_S", 0)


def zipBytes(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def u(date):
    return URL.format(dataset="cnep", suffix="CNEP", date=date)


@responses.activate
def testFindsLatestDateAndExtracts(tmp_path):
    responses.get(u("20261201"), status=403)
    responses.get(u("20261130"), status=206, body=b"x")
    responses.get(u("20261130"), body=zipBytes({"20261130_CNEP.csv": "a;b"}))
    fetched = directFile.extract(SOURCE, tmp_path, NOW)
    assert [f.path.relative_to(tmp_path).as_posix() for f in fetched] == [
        "zip/20261130_CNEP.zip", "20261130_CNEP.csv"]
    assert {f.referenceDate for f in fetched} == {"2026-11-30"}
    assert {f.url for f in fetched} == {u("20261130")}
    assert (tmp_path / "20261130_CNEP.csv").read_text() == "a;b"


@responses.activate
def testHonestUserAgent(tmp_path):
    responses.get(u("20261201"), status=206, body=b"x")
    responses.get(u("20261201"), body=zipBytes({"a.csv": "1"}))
    directFile.extract(SOURCE, tmp_path, NOW)
    assert len(responses.calls) == 2
    assert all(c.request.headers["User-Agent"].startswith("tcc-data/") for c in responses.calls)


@responses.activate
def testNothingFoundFails(tmp_path):
    for d in ("20261201", "20261130", "20261129", "20261128"):
        responses.get(u(d), status=403)
    with pytest.raises(ExtractionFailed, match="cnep"):
        directFile.extract(SOURCE, tmp_path, NOW)


@responses.activate
def testZipWithDangerousPathIsRejected(tmp_path):
    responses.get(u("20261201"), status=206, body=b"x")
    responses.get(u("20261201"), body=zipBytes({"../outside.csv": "1"}))
    with pytest.raises(ExtractionFailed):
        directFile.extract(SOURCE, tmp_path, NOW)
    assert not (tmp_path.parent / "outside.csv").exists()
