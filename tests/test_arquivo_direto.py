import io
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import responses

from tcc_data.extratores import ExtracaoFalhou, arquivo_direto
from tcc_data.fontes import Fonte

AGORA = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/{conjunto}/{data}_{sufixo}.zip"
FONTE = Fonte("cnep", "cgu", "arquivo_direto", True, True,
              {"conjunto": "cnep", "sufixo": "CNEP", "url": URL, "dias_sondagem": 3})


@pytest.fixture(autouse=True)
def sem_pausa(monkeypatch):
    monkeypatch.setattr(arquivo_direto, "PAUSA_S", 0)


def zip_bytes(membros):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, dado in membros.items():
            z.writestr(nome, dado)
    return buf.getvalue()


def u(data):
    return URL.format(conjunto="cnep", sufixo="CNEP", data=data)


@responses.activate
def test_acha_data_mais_recente_e_extrai(tmp_path):
    responses.get(u("20261201"), status=403)
    responses.get(u("20261130"), status=206, body=b"x")
    responses.get(u("20261130"), body=zip_bytes({"20261130_CNEP.csv": "a;b"}))
    obtidos = arquivo_direto.extrair(FONTE, tmp_path, AGORA)
    assert [o.caminho.relative_to(tmp_path).as_posix() for o in obtidos] == [
        "zip/20261130_CNEP.zip", "20261130_CNEP.csv"]
    assert {o.data_referencia for o in obtidos} == {"2026-11-30"}
    assert {o.url for o in obtidos} == {u("20261130")}
    assert (tmp_path / "20261130_CNEP.csv").read_text() == "a;b"


@responses.activate
def test_user_agent_honesto(tmp_path):
    responses.get(u("20261201"), status=206, body=b"x")
    responses.get(u("20261201"), body=zip_bytes({"a.csv": "1"}))
    arquivo_direto.extrair(FONTE, tmp_path, AGORA)
    assert len(responses.calls) == 2
    assert all(c.request.headers["User-Agent"].startswith("tcc-data/") for c in responses.calls)


@responses.activate
def test_nada_encontrado_falha(tmp_path):
    for d in ("20261201", "20261130", "20261129", "20261128"):
        responses.get(u(d), status=403)
    with pytest.raises(ExtracaoFalhou, match="cnep"):
        arquivo_direto.extrair(FONTE, tmp_path, AGORA)


@responses.activate
def test_zip_com_caminho_perigoso_e_rejeitado(tmp_path):
    responses.get(u("20261201"), status=206, body=b"x")
    responses.get(u("20261201"), body=zip_bytes({"../fora.csv": "1"}))
    with pytest.raises(ExtracaoFalhou):
        arquivo_direto.extrair(FONTE, tmp_path, AGORA)
    assert not (tmp_path.parent / "fora.csv").exists()
