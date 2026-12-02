"""Fixtures montadas a partir do esquema OpenAPI (https://dados.gov.br/v3/api-docs), não capturadas:
trocar pelas respostas reais quando houver DADOS_GOV_CHAVE (passo 1 da tarefa)."""
import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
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
ARQUIVO = "https://www.fnde.gov.br/plataforma-antonieta-de-barros-api/products/data-products/82/artifact"


def api():
    responses.get(dados_gov.API, json=BUSCA)
    responses.get(f"{dados_gov.API}/{CONJUNTO['id']}", json=CONJUNTO)


@responses.activate
def test_escolhe_recurso_de_repasses(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api()
    responses.get(ARQUIVO, body=gzip.compress(b"a;b\n"), content_type="application/gzip")
    [o] = dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert o.caminho == tmp_path / "PNAE_Repasses_Alunos_Escolas_Atendidas.txt.gz"
    assert gzip.decompress(o.caminho.read_bytes()) == b"a;b\n"
    assert (o.url, o.data_referencia) == (ARQUIVO, "2026-04-08")


@responses.activate
def test_chave_vai_no_cabecalho(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api()
    responses.get(ARQUIVO, body=b"x", content_type="application/gzip")
    dados_gov.extrair(FONTE, tmp_path, AGORA)
    busca, detalhe, arquivo = responses.calls
    assert busca.request.params == {"nomeConjuntoDados": NOME, "pagina": "1"}
    for c in (busca, detalhe):
        assert c.request.headers["chave-api-dados-abertos"] == "chave-teste"
    assert "chave-api-dados-abertos" not in arquivo.request.headers  # outro host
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


@responses.activate
def test_api_sem_arquivo_cai_no_plano_b_sem_lixo(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_GOV_CHAVE", "chave-teste")
    api()
    responses.get(ARQUIVO, body="<html>", content_type="text/html")  # link e uma pagina, nao o arquivo
    monkeypatch.setattr(dados_gov, "_plano_b", lambda f, p: [ArquivoObtido(p / "y", "u")])
    dados_gov.extrair(FONTE, tmp_path, AGORA)
    assert list(tmp_path.iterdir()) == []  # nada parcial para o esperar_download do plano B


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
