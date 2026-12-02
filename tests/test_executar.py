from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tcc_data import executar
from tcc_data.executar import ArquivoObtido, executar_base
from tcc_data.fontes import Fonte
from tcc_data.registro import ler

AGORA = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
FONTE = Fonte("x", "cgu", "http", True, True, {})


def usar(monkeypatch, conteudo):
    def extrair(fonte, pasta, agora):
        arq = pasta / "x.csv"
        arq.write_text(conteudo)
        return [ArquivoObtido(arq, "http://u/x.csv", "2026-11-30")]

    monkeypatch.setitem(executar.EXTRATORES, "http", extrair)


def rodar(tmp_path):
    return executar_base(FONTE, tmp_path, tmp_path / "reg.csv", "cli", AGORA)


def test_primeira_extracao_grava_e_registra(tmp_path, monkeypatch):
    usar(monkeypatch, "a")
    rodar(tmp_path)
    assert (tmp_path / "cgu/2026-12/x.csv").read_text() == "a"
    r = ler(tmp_path / "reg.csv")[0]
    assert (r.arquivo, r.modo, r.orgao, r.base, r.data_referencia, r.observacao) == (
        "cgu/2026-12/x.csv", "automatico", "cgu", "x", "2026-11-30", "")
    assert r.extraido_em == AGORA.isoformat() and r.tamanho_bytes == 1


def test_mesmo_hash_no_mes_vira_sem_mudanca(tmp_path, monkeypatch):
    usar(monkeypatch, "a")
    rodar(tmp_path)
    rodar(tmp_path)
    regs = ler(tmp_path / "reg.csv")
    assert len(list((tmp_path / "cgu/2026-12").iterdir())) == 1
    assert len(regs) == 2 and regs[1].observacao == "sem mudança"
    assert regs[1].arquivo == regs[0].arquivo and regs[1].sha256 == regs[0].sha256


def test_hash_diferente_mesmo_nome_ganha_sufixo(tmp_path, monkeypatch):
    usar(monkeypatch, "a")
    rodar(tmp_path)
    usar(monkeypatch, "b")
    rodar(tmp_path)
    assert (tmp_path / "cgu/2026-12/x.csv").read_text() == "a"
    assert (tmp_path / "cgu/2026-12/x_20261201T040000.csv").read_text() == "b"
    r = ler(tmp_path / "reg.csv")[1]
    assert r.observacao == "extração adicional"
    assert r.arquivo == "cgu/2026-12/x_20261201T040000.csv"


def test_subpasta_preservada(tmp_path, monkeypatch):
    def extrair(fonte, pasta, agora):
        (pasta / "zip").mkdir()
        arq = pasta / "zip" / "z.zip"
        arq.write_text("z")
        return [ArquivoObtido(arq, "u")]

    monkeypatch.setitem(executar.EXTRATORES, "http", extrair)
    rodar(tmp_path)
    assert (tmp_path / "cgu/2026-12/zip/z.zip").exists()
    assert ler(tmp_path / "reg.csv")[0].arquivo == "cgu/2026-12/zip/z.zip"


def test_falha_no_meio_nao_deixa_rastro(tmp_path, monkeypatch):
    def extrair(fonte, pasta, agora):
        (pasta / "x.csv").write_text("meio")
        raise OSError("caiu")

    monkeypatch.setitem(executar.EXTRATORES, "http", extrair)
    with pytest.raises(OSError):
        rodar(tmp_path)
    assert not (tmp_path / "cgu/2026-12").exists()
    assert not (tmp_path / "reg.csv").exists()
    assert not (tmp_path / ".tmp/x").exists()


def test_terceira_extracao_mesmo_instante_nao_sobrescreve(tmp_path, monkeypatch):
    for c in "abc":
        usar(monkeypatch, c)
        rodar(tmp_path)
    pasta = tmp_path / "cgu/2026-12"
    assert (pasta / "x.csv").read_text() == "a"
    assert (pasta / "x_20261201T040000.csv").read_text() == "b"
    assert (pasta / "x_20261201T040000_2.csv").read_text() == "c"
