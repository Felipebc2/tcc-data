"""Fixtures: respostas reais da API do dados.gov.br (capturadas em 02/12/2026 com chave; sem a chave
e sem os campos responsavel/emailResponsavel do conjunto)."""
import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import requests
import responses

from tcc_data.extratores import EXTRATORES, ArquivoObtido, ExtracaoFalhou, dados_gov
from tcc_data.fontes import Fonte

AGORA = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
FIX = Path(__file__).parent / "fixtures"
NOME = "Programa Nacional de Alimentação Escolar (PNAE)"
FONTE = Fonte("pnae_repasses", "fnde", "dados_gov", True, True,
              {"nome_conjunto": NOME, "recurso_contem": "PNAE_Repasses_Alunos_Escolas_Atendidas"})
BUSCA = json.loads((FIX / "dados_gov_busca.json").read_text())
CONJUNTO = json.loads((FIX / "dados_gov_conjunto.json").read_text())
LINK = "https://www.fnde.gov.br/plataforma-antonieta-de-barros/dados/produtos-de-dados/visualizar/82"
ARQUIVO_SINTETICO = "https://exemplo.invalido/sintetico/repasses.txt.gz"


def api(conjunto=CONJUNTO):
    responses.get(dados_gov.API, json=BUSCA)
    responses.get(f"{dados_gov.API}/{conjunto['id']}", json=conjunto)


def conjunto_sintetico():
    """SINTETICO: o recurso de repasses apontando direto para um arquivo (o real aponta para uma pagina)."""
    c = json.loads(json.dumps(CONJUNTO))
    r = next(r for r in c["recursos"] if r["link"] == LINK)
    r.update(link=ARQUIVO_SINTETICO, nomeArquivo="repasses_sintetico.txt.gz",
             dataUltimaAtualizacaoArquivo="2026-04-08T15:51:46")
    return c


def plano_b_ok(f, p):
    return [ArquivoObtido(p / "y", "u")]


def test_fixture_real_so_um_recurso_de_repasses():
    achados = [r["titulo"] for r in CONJUNTO["recursos"]
               if dados_gov.casa(FONTE.params["recurso_contem"], r["titulo"], r["link"], r["nomeArquivo"])]
    assert achados == ["PNAE Repasses, Alunos e Escolas Atendidas"]


@responses.activate
def test_api_real_link_e_pagina_cai_no_plano_b(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api()
    responses.get(LINK, body="<html>", content_type="text/html; charset=utf-8")
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b_ok)
    with pytest.raises(dados_gov._SemArquivo, match="é uma página"):
        dados_gov._via_api(FONTE, tmp_path, "chave-teste")
    [o] = dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert o.observacao == "via página pública"
    assert f"API: o link do recurso é uma página, não o arquivo: {LINK}" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []  # nada parcial para o esperar_download do plano B


@responses.activate
def test_recurso_com_link_direto_sintetico(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api(conjunto_sintetico())
    responses.get(ARQUIVO_SINTETICO, body=gzip.compress(b"a;b\n"), content_type="application/gzip")
    [o] = dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert o.caminho == tmp_path / "repasses_sintetico.txt.gz"
    assert gzip.decompress(o.caminho.read_bytes()) == b"a;b\n"
    assert (o.url, o.data_referencia) == (ARQUIVO_SINTETICO, "2026-04-08")


@responses.activate
def test_chave_vai_no_cabecalho(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api()
    responses.get(LINK, body="<html>", content_type="text/html")
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b_ok)
    dados_gov.extrair(FONTE, tmp_path, AGORA)
    busca, detalhe, pagina = responses.calls
    assert busca.request.params == {"nomeConjuntoDados": NOME, "pagina": "1"}
    for c in (busca, detalhe):
        assert c.request.headers["chave-api-dados-abertos"] == "chave-teste"
    assert "chave-api-dados-abertos" not in pagina.request.headers  # outro host
    assert all(c.request.headers["User-Agent"].startswith("tcc-data/") for c in responses.calls)


def test_sem_chave_usa_plano_b(tmp_path, monkeypatch):
    monkeypatch.delenv("DADOS_GOV_CHAVE", raising=False)
    chamadas = []

    def plano_b(fonte, pasta):
        chamadas.append(fonte.id)
        return [ArquivoObtido(pasta / "x.txt.gz", "https://exemplo/x")]
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b)
    [o] = dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert chamadas == ["pnae_repasses"]
    assert o.observacao == "via página pública"


def test_tudo_falha(tmp_path, monkeypatch):
    monkeypatch.delenv("DADOS_GOV_CHAVE", raising=False)

    def plano_b(fonte, pasta):
        raise ExtracaoFalhou("página pediu login")
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b)
    with pytest.raises(ExtracaoFalhou, match="sem DADOS_GOV_CHAVE.*login"):
        dados_gov.extrair(FONTE, tmp_path, AGORA)


def test_auxiliares():
    assert dados_gov.slug(NOME) == "programa-nacional-de-alimentacao-escolar-pnae"
    assert dados_gov.casa("PNAE_Repasses_Alunos_Escolas_Atendidas", "PNAE Repasses, Alunos e Escolas Atendidas")
    assert not dados_gov.casa("PNAE_Repasses_Alunos_Escolas_Atendidas", "Demonstrativo de Receitas (PNAE)")
    assert dados_gov.data_iso("Arquivo atualizado em: 08/04/2026 - 15:51:46") == "2026-04-08"
    assert dados_gov.data_iso("2026-04-08T15:51:46") == "2026-04-08"
    assert dados_gov.data_iso("Indisponível") == ""


def test_registrado():
    assert EXTRATORES["dados_gov"] is dados_gov.extrair


@responses.activate
def test_chave_sem_espacos(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", " chave-teste\n")
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b_ok)
    api()
    responses.get(LINK, body="<html>", content_type="text/html")
    dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert responses.calls[0].request.headers["chave-api-dados-abertos"] == "chave-teste"


def _plano_b_falha(fonte, pasta):
    raise ExtracaoFalhou("fora do ar")


@responses.activate
def test_motivo_da_api_nao_expoe_a_chave(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    responses.get(dados_gov.API, body=requests.ConnectionError("cabecalho chave-teste recusado"))
    monkeypatch.setattr(dados_gov, "_plano_b", _plano_b_falha)
    with pytest.raises(ExtracaoFalhou) as e:
        dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert "ConnectionError" in str(e.value) and "chave-teste" not in str(e.value)


@responses.activate
def test_motivo_da_api_traz_o_status(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    responses.get(dados_gov.API, status=401, body="chave-teste invalida")
    monkeypatch.setattr(dados_gov, "_plano_b", _plano_b_falha)
    with pytest.raises(ExtracaoFalhou) as e:
        dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert "401" in str(e.value) and "chave-teste" not in str(e.value)


@responses.activate
def test_api_com_formato_mudado_cai_no_plano_b_e_avisa(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    responses.get(dados_gov.API, json={"registros": []})  # era uma lista
    monkeypatch.setattr(dados_gov, "_plano_b", lambda f, p: [ArquivoObtido(p / "y", "u")])
    [o] = dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert o.observacao == "via página pública"
    assert "API: AttributeError" in capsys.readouterr().err


# --- endereco direto do FNDE (decisao do autor, 02/12/2026) ---
FONTE_DIRETA = Fonte("pnae_repasses", "fnde", "dados_gov", True, True, {**FONTE.params, "produto_fnde": 82})
ARTEFATO = dados_gov.ARTEFATO.format(id=82)
NOME_REAL = "PNAE_Repasses_Alunos_Escolas_Atendidas.txt.gz"


def _artefato(nome=NOME_REAL, **kw):
    kw.setdefault("content_type", "application/gzip")
    responses.get(ARTEFATO, body=b"conteudo", headers={"Content-Disposition": f'attachment; filename="{nome}"'}, **kw)


@responses.activate
def test_direto_baixa_com_o_nome_do_cabecalho(tmp_path, monkeypatch):
    monkeypatch.delenv("DADOS_GOV_CHAVE", raising=False)
    monkeypatch.setattr(dados_gov, "_plano_b", _plano_b_falha)
    _artefato()
    [o] = dados_gov.extrair(FONTE_DIRETA, tmp_path, AGORA)
    assert o.caminho == tmp_path / NOME_REAL and o.caminho.read_bytes() == b"conteudo"
    assert o.url == ARTEFATO
    assert o.observacao == "via endereço direto do FNDE (não documentado)"
    assert responses.calls[0].request.headers["User-Agent"].startswith("tcc-data/")


@responses.activate
def test_direto_html_cai_no_plano_b(tmp_path, monkeypatch):
    monkeypatch.delenv("DADOS_GOV_CHAVE", raising=False)
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b_ok)
    responses.get(ARTEFATO, body="<html>", content_type="text/html")
    [o] = dados_gov.extrair(FONTE_DIRETA, tmp_path, AGORA)
    assert o.observacao == "via página pública"


@responses.activate
def test_direto_html_cai_na_api(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    responses.get(ARTEFATO, status=403)
    api(conjunto_sintetico())
    responses.get(ARQUIVO_SINTETICO, body=b"x", content_type="application/gzip")
    [o] = dados_gov.extrair(FONTE_DIRETA, tmp_path, AGORA)
    assert o.caminho.name == "repasses_sintetico.txt.gz"


@responses.activate
def test_direto_nome_com_caminho_vira_nome_base(tmp_path):
    _artefato("../PNAE_Repasses_Alunos_Escolas_Atendidas.gz")
    [o] = dados_gov._via_direto(FONTE_DIRETA, tmp_path)
    assert o.caminho == tmp_path / "PNAE_Repasses_Alunos_Escolas_Atendidas.gz"


@responses.activate
def test_direto_nome_diferente_vai_para_a_proxima_rota(tmp_path, monkeypatch):
    monkeypatch.delenv("DADOS_GOV_CHAVE", raising=False)
    monkeypatch.setattr(dados_gov, "_plano_b", plano_b_ok)
    _artefato("outro.txt.gz")
    [o] = dados_gov.extrair(FONTE_DIRETA, tmp_path, AGORA)
    assert o.observacao == "via página pública" and not (tmp_path / "outro.txt.gz").exists()
