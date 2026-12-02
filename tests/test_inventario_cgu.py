from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import requests
import responses

from tcc_data.extratores import arquivo_direto
from tcc_data.inventario_cgu import URL, inventariar

AGORA = datetime(2026, 12, 2, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))


@pytest.fixture(autouse=True)
def sem_pausa(monkeypatch):
    monkeypatch.setattr(arquivo_direto, "PAUSA_S", 0)


def u(c, d, s):
    return URL.format(conjunto=c, data=d, sufixo=s)


@responses.activate
def test_tamanho_pelo_content_range():
    responses.get(u("ceis", "20261202", "CEIS"), status=206, body=b"x",
                  headers={"Content-Range": "bytes 0-0/208552"})
    [l] = inventariar([{"conjunto": "ceis", "sufixo": "CEIS", "padrao": "diario"}], AGORA)
    assert (l["disponivel"], l["data_arquivo"], l["tamanho_bytes"]) == (True, "20261202", 208552)


@responses.activate
def test_indisponivel_registrado():
    for d in ["202612", "202611", "202610", "202609", "202608"]:
        responses.get(u("x", d, "X"), status=403)
    [l] = inventariar([{"conjunto": "x", "sufixo": "X", "padrao": "mensal"}], AGORA)
    assert l["disponivel"] is False and l["url"] == "" and l["tamanho_bytes"] == ""


@responses.activate
def test_anual_volta_dois_anos():
    for d in ["2026", "2025"]:
        responses.get(u("y", d, "Y"), status=403)
    responses.get(u("y", "2024", "Y"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/5"})
    [l] = inventariar([{"conjunto": "y", "sufixo": "Y", "padrao": "anual"}], AGORA)
    assert l["data_arquivo"] == "2024"


C = [{"conjunto": "a", "sufixo": "A", "padrao": "anual"},
     {"conjunto": "b", "sufixo": "B", "padrao": "anual"}]


def _ok_b():
    responses.get(u("b", "2026", "B"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/9"})


@responses.activate
@pytest.mark.parametrize("status", [429, 503])
def test_status_inesperado_e_erro_e_segue(status, capsys):
    responses.get(u("a", "2026", "A"), status=status)
    _ok_b()
    erros = []
    la, lb = inventariar(C, AGORA, erros)
    assert erros == ["a"] and la["disponivel"] is False and la["url"] == u("a", "2026", "A")
    assert f"a: erro {status}" in capsys.readouterr().err
    assert lb["disponivel"] is True and lb["tamanho_bytes"] == 9


@responses.activate
def test_excecao_de_rede_nao_perde_outras_linhas(capsys):
    responses.get(u("a", "2026", "A"), body=requests.ConnectionError("x"))
    _ok_b()
    erros = []
    _, lb = inventariar(C, AGORA, erros)
    assert erros == ["a"] and lb["disponivel"] is True
    assert "a: erro ConnectionError" in capsys.readouterr().err


@responses.activate
def test_lista_de_sufixos_usa_o_que_responde():
    responses.get(u("z", "2026", "Z1"), status=403)
    responses.get(u("z", "2025", "Z1"), status=403)
    responses.get(u("z", "2024", "Z1"), status=403)
    responses.get(u("z", "2026", "Z2"), status=206, body=b"x", headers={"Content-Range": "bytes 0-0/7"})
    [l] = inventariar([{"conjunto": "z", "sufixos": ["Z1", "Z2"], "padrao": "anual"}], AGORA)
    assert l["disponivel"] and l["url"] == u("z", "2026", "Z2") and l["tamanho_bytes"] == 7
