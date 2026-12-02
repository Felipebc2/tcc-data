from pathlib import Path

import pytest

from tcc_data import __main__ as cli
from tcc_data import executar
from tcc_data.extratores import ArquivoObtido
from tcc_data.fontes import carregar_fontes
from tcc_data.registro import ler

RAIZ = Path(__file__).parent.parent


def escrever(tmp_path, texto):
    p = tmp_path / "f.yaml"
    p.write_text(texto)
    return p


def test_carrega_seis_bases():
    fs = carregar_fontes(RAIZ / "fontes.yaml")
    assert [f.id for f in fs] == [
        "ceis", "cnep", "ceaf", "cepim", "pnae_repasses", "sancoes_sem_procedimento_mec"]
    assert all(f.ativo and f.vault for f in fs)
    assert fs[0].params["dias_sondagem"] == 15 and "{data}" in fs[0].params["url"]


def test_tipo_invalido_falha(tmp_path):
    p = escrever(tmp_path, "fontes:\n- {id: zzz, orgao: o, tipo: ruim, ativo: true, vault: true, params: {}}\n")
    with pytest.raises(ValueError, match="zzz"):
        carregar_fontes(p)


def test_id_duplicado_falha(tmp_path):
    f = "- {id: a, orgao: o, tipo: arquivo_direto, ativo: true, vault: true, params: {}}\n"
    with pytest.raises(ValueError, match="a"):
        carregar_fontes(escrever(tmp_path, "fontes:\n" + f + f))


def test_chave_ausente_falha(tmp_path):
    with pytest.raises(ValueError, match="a"):
        carregar_fontes(escrever(tmp_path, "fontes:\n- {id: a, orgao: o}\n"))


def preparar(tmp_path, monkeypatch, falha=None):
    y = ""
    for i in ("a", "b"):
        y += f"- {{id: {i}, orgao: o, tipo: fake, ativo: true, vault: true, params: {{}}}}\n"
    monkeypatch.setenv("TCC_FONTES", str(escrever(tmp_path, "fontes:\n" + y)))
    monkeypatch.setenv("TCC_DADOS", str(tmp_path / "dados"))
    monkeypatch.setattr("tcc_data.fontes.TIPOS", {"arquivo_direto", "fake"})

    def extrair(fonte, pasta, agora):
        if fonte.id == falha:
            raise RuntimeError("quebrou")
        arq = pasta / f"{fonte.id}.csv"
        arq.write_text(fonte.id)
        return [ArquivoObtido(arq, "http://u", "2026-11-30")]

    monkeypatch.setitem(executar.EXTRATORES, "fake", extrair)
    return tmp_path / "reg.csv"


def test_cli_base_unica(tmp_path, monkeypatch):
    reg = preparar(tmp_path, monkeypatch)
    assert cli.main(["extrair", "--base", "a", "--registro", str(reg)]) == 0
    assert [r.base for r in ler(reg)] == ["a"]


def test_cli_base_desconhecida(tmp_path, monkeypatch):
    reg = preparar(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        cli.main(["extrair", "--base", "zz", "--registro", str(reg)])
    assert e.value.code == 2


def test_cli_falha_em_uma_continua(tmp_path, monkeypatch, capsys):
    reg = preparar(tmp_path, monkeypatch, falha="a")
    assert cli.main(["extrair", "--todas", "--registro", str(reg)]) == 1
    assert [r.base for r in ler(reg)] == ["b"]
    assert "a: quebrou" in capsys.readouterr().err


def test_cli_tipo_sem_extrator_mensagem_clara(tmp_path, monkeypatch, capsys):
    reg = preparar(tmp_path, monkeypatch)
    monkeypatch.delitem(executar.EXTRATORES, "fake")
    assert cli.main(["extrair", "--base", "a", "--registro", str(reg)]) == 1
    assert "a: sem extrator registrado para o tipo 'fake'" in capsys.readouterr().err
