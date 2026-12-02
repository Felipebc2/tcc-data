from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import requests
import responses

from tcc_data.cguInventory import URL, inventory
from tcc_data.extractors import directFile

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.fixture(autouse=True)
def noPause(monkeypatch):
    monkeypatch.setattr(directFile, "PAUSE_S", 0)


def u(c, d, s):
    return URL.format(dataset=c, date=d, suffix=s)


@responses.activate
def testSizeFromContentRange():
    responses.get(u("ceis", "20261202", "CEIS"), status=206, body=b"x",
                  headers={"Content-Range": "bytes 0-0/208552"})
    [r] = inventory([{"conjunto": "ceis", "sufixo": "CEIS", "padrao": "diario"}], NOW)
    assert (r["disponivel"], r["data_arquivo"], r["tamanho_bytes"]) == (True, "20261202", 208552)


@responses.activate
def testUnavailableIsRecorded():
    for d in ["202612", "202611", "202610", "202609", "202608"]:
        responses.get(u("x", d, "X"), status=403)
    [r] = inventory([{"conjunto": "x", "sufixo": "X", "padrao": "mensal"}], NOW)
    assert r["disponivel"] is False and r["url"] == "" and r["tamanho_bytes"] == ""


@responses.activate
def testYearlyGoesBackTwoYears():
    for d in ["2026", "2025"]:
        responses.get(u("y", d, "Y"), status=403)
    responses.get(u("y", "2024", "Y"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/5"})
    [r] = inventory([{"conjunto": "y", "sufixo": "Y", "padrao": "anual"}], NOW)
    assert r["data_arquivo"] == "2024"


C = [{"conjunto": "a", "sufixo": "A", "padrao": "anual"},
     {"conjunto": "b", "sufixo": "B", "padrao": "anual"}]


def _okB():
    responses.get(u("b", "2026", "B"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/9"})


@responses.activate
@pytest.mark.parametrize("status", [429, 503])
def testUnexpectedStatusIsErrorAndGoesOn(status, capsys):
    responses.get(u("a", "2026", "A"), status=status)
    _okB()
    errors = []
    ra, rb = inventory(C, NOW, errors)
    assert errors == ["a"] and ra["disponivel"] is False and ra["url"] == u("a", "2026", "A")
    assert f"a: error {status}" in capsys.readouterr().err
    assert rb["disponivel"] is True and rb["tamanho_bytes"] == 9


@responses.activate
def testNetworkExceptionDoesNotLoseOtherRows(capsys):
    responses.get(u("a", "2026", "A"), body=requests.ConnectionError("x"))
    _okB()
    errors = []
    _, rb = inventory(C, NOW, errors)
    assert errors == ["a"] and rb["disponivel"] is True
    assert "a: error ConnectionError" in capsys.readouterr().err


@responses.activate
def testSuffixListUsesTheOneThatAnswers():
    responses.get(u("z", "2026", "Z1"), status=403)
    responses.get(u("z", "2025", "Z1"), status=403)
    responses.get(u("z", "2024", "Z1"), status=403)
    responses.get(u("z", "2026", "Z2"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/7"})
    [r] = inventory([{"conjunto": "z", "sufixos": ["Z1", "Z2"], "padrao": "anual"}], NOW)
    assert r["disponivel"] and r["url"] == u("z", "2026", "Z2") and r["tamanho_bytes"] == 7
