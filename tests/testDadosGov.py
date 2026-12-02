"""Fixtures: real dados.gov.br API responses (captured on 02/12/2026 with a key; without the key and
without the dataset's responsavel/emailResponsavel fields)."""
import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import requests
import responses

from tcc_data.extractors import EXTRACTORS, ExtractionFailed, FetchedFile, dadosGov
from tcc_data.sources import Source

NOW = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
FIX = Path(__file__).parent / "fixtures"
NAME = "Programa Nacional de Alimentação Escolar (PNAE)"
SOURCE = Source("pnae_repasses", "fnde", "dadosGov", True, True,
                {"datasetName": NAME, "resourceContains": "PNAE_Repasses_Alunos_Escolas_Atendidas"})
SEARCH = json.loads((FIX / "dadosGovSearch.json").read_text())
DATASET = json.loads((FIX / "dadosGovDataset.json").read_text())
LINK = "https://www.fnde.gov.br/plataforma-antonieta-de-barros/dados/produtos-de-dados/visualizar/82"
SYNTHETIC_FILE = "https://exemplo.invalido/sintetico/repasses.txt.gz"


def api(dataset=DATASET):
    responses.get(dadosGov.API, json=SEARCH)
    responses.get(f"{dadosGov.API}/{dataset['id']}", json=dataset)


def syntheticDataset():
    """SYNTHETIC: the repasses resource pointing straight at a file (the real one points at a page)."""
    c = json.loads(json.dumps(DATASET))
    r = next(r for r in c["recursos"] if r["link"] == LINK)
    r.update(link=SYNTHETIC_FILE, nomeArquivo="repasses_sintetico.txt.gz",
             dataUltimaAtualizacaoArquivo="2026-04-08T15:51:46")
    return c


def planBOk(f, p):
    return [FetchedFile(p / "y", "u")]


def testRealFixtureHasOnlyOneRepassesResource():
    found = [r["titulo"] for r in DATASET["recursos"]
             if dadosGov.matches(SOURCE.params["resourceContains"], r["titulo"], r["link"], r["nomeArquivo"])]
    assert found == ["PNAE Repasses, Alunos e Escolas Atendidas"]


@responses.activate
def testRealApiLinkIsPageFallsToPlanB(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    api()
    responses.get(LINK, body="<html>", content_type="text/html; charset=utf-8")
    monkeypatch.setattr(dadosGov, "_planB", planBOk)
    with pytest.raises(dadosGov._NoFile, match="is a page"):
        dadosGov._viaApi(SOURCE, tmp_path, "chave-teste")
    [f] = dadosGov.extract(SOURCE, tmp_path, NOW)
    assert f.note == f"via página pública; {dadosGov.API_PAGE}"
    assert dadosGov.API_PAGE in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []  # nothing partial for plan B's waitForDownload


@responses.activate
def testResourceWithSyntheticDirectLink(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    api(syntheticDataset())
    responses.get(SYNTHETIC_FILE, body=gzip.compress(b"a;b\n"), content_type="application/gzip")
    [f] = dadosGov.extract(SOURCE, tmp_path, NOW)
    assert f.path == tmp_path / "repasses_sintetico.txt.gz"
    assert gzip.decompress(f.path.read_bytes()) == b"a;b\n"
    assert (f.url, f.referenceDate) == (SYNTHETIC_FILE, "2026-04-08")


@responses.activate
def testKeyGoesInTheHeader(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    api()
    responses.get(LINK, body="<html>", content_type="text/html")
    monkeypatch.setattr(dadosGov, "_planB", planBOk)
    dadosGov.extract(SOURCE, tmp_path, NOW)
    search, detail, page = responses.calls
    assert search.request.params == {"nomeConjuntoDados": NAME, "pagina": "1"}
    for c in (search, detail):
        assert c.request.headers["chave-api-dados-abertos"] == "chave-teste"
    assert "chave-api-dados-abertos" not in page.request.headers  # another host
    assert all(c.request.headers["User-Agent"].startswith("tcc-data/") for c in responses.calls)


def testWithoutKeyUsesPlanB(tmp_path, monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    calls = []

    def planB(source, folder):
        calls.append(source.id)
        return [FetchedFile(folder / "x.txt.gz", "https://exemplo/x")]
    monkeypatch.setattr(dadosGov, "_planB", planB)
    [f] = dadosGov.extract(SOURCE, tmp_path, NOW)
    assert calls == ["pnae_repasses"]
    assert f.note == "via página pública"


def testEverythingFails(tmp_path, monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)

    def planB(source, folder):
        raise ExtractionFailed("page asked for login")
    monkeypatch.setattr(dadosGov, "_planB", planB)
    with pytest.raises(ExtractionFailed, match="no DATA_GOV_API_KEY.*login"):
        dadosGov.extract(SOURCE, tmp_path, NOW)


def testHelpers():
    assert dadosGov.slug(NAME) == "programa-nacional-de-alimentacao-escolar-pnae"
    assert dadosGov.matches("PNAE_Repasses_Alunos_Escolas_Atendidas", "PNAE Repasses, Alunos e Escolas Atendidas")
    assert not dadosGov.matches("PNAE_Repasses_Alunos_Escolas_Atendidas", "Demonstrativo de Receitas (PNAE)")
    assert dadosGov.isoDate("Arquivo atualizado em: 08/04/2026 - 15:51:46") == "2026-04-08"
    assert dadosGov.isoDate("2026-04-08T15:51:46") == "2026-04-08"
    assert dadosGov.isoDate("Indisponível") == ""


def testRegistered():
    assert EXTRACTORS["dadosGov"] is dadosGov.extract


@responses.activate
def testKeyWithoutSpaces(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", " chave-teste\n")
    monkeypatch.setattr(dadosGov, "_planB", planBOk)
    api()
    responses.get(LINK, body="<html>", content_type="text/html")
    dadosGov.extract(SOURCE, tmp_path, NOW)
    assert responses.calls[0].request.headers["chave-api-dados-abertos"] == "chave-teste"


def _planBFails(source, folder):
    raise ExtractionFailed("down")


@responses.activate
def testApiReasonDoesNotExposeTheKey(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    responses.get(dadosGov.API, body=requests.ConnectionError("header chave-teste refused"))
    monkeypatch.setattr(dadosGov, "_planB", _planBFails)
    with pytest.raises(ExtractionFailed) as e:
        dadosGov.extract(SOURCE, tmp_path, NOW)
    assert "ConnectionError" in str(e.value) and "chave-teste" not in str(e.value)


@responses.activate
def testApiReasonCarriesTheStatus(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    responses.get(dadosGov.API, status=401, body="chave-teste invalid")
    monkeypatch.setattr(dadosGov, "_planB", _planBFails)
    with pytest.raises(ExtractionFailed) as e:
        dadosGov.extract(SOURCE, tmp_path, NOW)
    assert "401" in str(e.value) and "chave-teste" not in str(e.value)


@responses.activate
def testApiWithChangedFormatFallsToPlanBAndWarns(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    responses.get(dadosGov.API, json={"registros": []})  # it was a list
    monkeypatch.setattr(dadosGov, "_planB", lambda f, p: [FetchedFile(p / "y", "u")])
    [f] = dadosGov.extract(SOURCE, tmp_path, NOW)
    assert f.note == "via página pública; API do dados.gov.br: falhou (AttributeError)"
    assert "falhou (AttributeError)" in capsys.readouterr().err


# --- FNDE direct address (author's decision, 02/12/2026) ---
DIRECT_SOURCE = Source("pnae_repasses", "fnde", "dadosGov", True, True, {**SOURCE.params, "fndeProduct": 82})
ARTIFACT = dadosGov.ARTIFACT.format(id=82)
REAL_NAME = "PNAE_Repasses_Alunos_Escolas_Atendidas.txt.gz"


def _artifact(name=REAL_NAME, **kw):
    kw.setdefault("content_type", "application/gzip")
    responses.get(ARTIFACT, body=b"content", headers={"Content-Disposition": f'attachment; filename="{name}"'}, **kw)


@responses.activate
def testDirectDownloadsWithTheHeaderName(tmp_path, monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr(dadosGov, "_planB", _planBFails)
    _artifact()
    [f] = dadosGov.extract(DIRECT_SOURCE, tmp_path, NOW)
    assert f.path == tmp_path / REAL_NAME and f.path.read_bytes() == b"content"
    assert f.url == ARTIFACT
    assert f.note == "via endereço direto do FNDE (não documentado)"
    assert responses.calls[0].request.headers["User-Agent"].startswith("tcc-data/")


@responses.activate
def testDirectHtmlFallsToPlanB(tmp_path, monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr(dadosGov, "_planB", planBOk)
    responses.get(ARTIFACT, body="<html>", content_type="text/html")
    [f] = dadosGov.extract(DIRECT_SOURCE, tmp_path, NOW)
    assert f.note == "via página pública"


@responses.activate
def testDirectFailureFallsToApi(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    responses.get(ARTIFACT, status=403)
    api(syntheticDataset())
    responses.get(SYNTHETIC_FILE, body=b"x", content_type="application/gzip")
    [f] = dadosGov.extract(DIRECT_SOURCE, tmp_path, NOW)
    assert f.path.name == "repasses_sintetico.txt.gz"
    assert f.note == dadosGov.API_DELIVERS


@responses.activate
def testDirectNameWithPathBecomesBaseName(tmp_path):
    _artifact("../PNAE_Repasses_Alunos_Escolas_Atendidas.gz")
    [f] = dadosGov._viaDirect(DIRECT_SOURCE, tmp_path)
    assert f.path == tmp_path / "PNAE_Repasses_Alunos_Escolas_Atendidas.gz"


@responses.activate
def testDirectDifferentNameGoesToNextRoute(tmp_path, monkeypatch):
    monkeypatch.delenv("DATA_GOV_API_KEY", raising=False)
    monkeypatch.setattr(dadosGov, "_planB", planBOk)
    _artifact("outro.txt.gz")
    [f] = dadosGov.extract(DIRECT_SOURCE, tmp_path, NOW)
    assert f.note == "via página pública" and not (tmp_path / "outro.txt.gz").exists()


@responses.activate
def testDirectRouteStillMeasuresTheApi(tmp_path, monkeypatch):
    """The direct route delivers the file, and the note records what the official API did this month."""
    monkeypatch.setenv("DATA_GOV_API_KEY", "chave-teste")
    monkeypatch.setattr(dadosGov, "_planB", _planBFails)
    _artifact()
    api()
    responses.get(LINK, body="<html>", content_type="text/html; charset=utf-8")
    [f] = dadosGov.extract(DIRECT_SOURCE, tmp_path, NOW)
    assert f.path.name == REAL_NAME
    assert f.note == f"via endereço direto do FNDE (não documentado); {dadosGov.API_PAGE}"
