"""Recurso de um conjunto do dados.gov.br (PNAE do FNDE).

0. Endereco direto do artefato do FNDE (param `produto_fnde`), o mesmo que o botao "Exportar
   artefato" chama; nao e documentado (decisao do autor, 02/12/2026).
1. API do portal com DADOS_GOV_CHAVE (variavel de ambiente).
2. Plano B, sem chave ou sem o arquivo pela API: a pagina publica do conjunto no Chromium headless,
   sem login. O recurso do FNDE abre a Plataforma Antonieta de Barros, onde "Exportar artefato"
   baixa o arquivo.
"""
import os
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import requests
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tcc_data import USER_AGENT
from tcc_data.extratores import EXTRATORES, ArquivoObtido, ExtracaoFalhou
from tcc_data.navegador import abrir_chromium, esperar_download

API = "https://dados.gov.br/dados/api/publico/conjuntos-dados"
PAGINA = "https://dados.gov.br/dados/conjuntos-dados/{slug}"
TIMEOUT = 60
ARTEFATO = "https://www.fnde.gov.br/plataforma-antonieta-de-barros-api/products/data-products/{id}/artifact"

# Seletores conferidos em 02/12/2026.
BOTAO_RECURSO = "#btnDownloadUrl"  # "Acessar o recurso": abre o link do recurso com window.open
TITULO_RECURSO = "./ancestor::div[.//h4][1]//h4"  # titulo do cartao do botao
EXPORTAR = 'button[aria-label="Exportar artefato"]'  # Plataforma Antonieta de Barros (FNDE)
ATUALIZADO = "[data-testid=artifact-updatedAt]"  # "Arquivo atualizado em: 08/04/2026 - 15:51:46"
ESPERA_S = 60
DOWNLOAD_S = 300


def _palavras(texto):
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z0-9]+", sem_acento.lower())


def slug(nome):
    return "-".join(_palavras(nome))


def casa(alvo, *textos):
    """Todas as palavras de `alvo` aparecem nos textos ("A_B_C" casa com o titulo "A, B e C")."""
    return set(_palavras(alvo)) <= set(_palavras(" ".join(t or "" for t in textos)))


def data_iso(texto):
    if m := re.search(r"(\d{4})-(\d{2})-(\d{2})", texto or ""):
        return "-".join(m.groups())
    if m := re.search(r"(\d{2})/(\d{2})/(\d{4})", texto or ""):
        return f"{m[3]}-{m[2]}-{m[1]}"
    return ""


class _SemArquivo(Exception):
    pass


def _via_api(fonte, pasta, chave):
    p = fonte.params
    h = {"User-Agent": USER_AGENT, "chave-api-dados-abertos": chave}
    r = requests.get(API, params={"nomeConjuntoDados": p["nome_conjunto"], "pagina": 1},
                     headers=h, timeout=TIMEOUT)
    r.raise_for_status()
    conjunto = next((c for c in r.json() if c.get("title") == p["nome_conjunto"]), None)
    if not conjunto:
        raise _SemArquivo(f"conjunto {p['nome_conjunto']!r} não encontrado")
    r = requests.get(f"{API}/{conjunto['id']}", headers=h, timeout=TIMEOUT)
    r.raise_for_status()
    recurso = next((x for x in r.json().get("recursos") or []
                    if casa(p["recurso_contem"], x.get("titulo"), x.get("link"), x.get("nomeArquivo"))),
                   None)
    if not recurso or not recurso.get("link"):
        raise _SemArquivo(f"recurso {p['recurso_contem']!r} não encontrado")
    link = recurso["link"]
    nome = PurePosixPath(recurso.get("nomeArquivo") or link.split("?")[0]).name
    if not nome:
        raise _SemArquivo(f"recurso sem nome de arquivo: {link}")
    destino = pasta / nome
    # a chave fica no dados.gov.br: o arquivo esta em outro host
    with requests.get(link, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if r.headers.get("Content-Type", "").startswith("text/html"):
            raise _SemArquivo(f"o link do recurso é uma página, não o arquivo: {link}")
        try:
            with open(destino, "wb") as f:
                f.writelines(r.iter_content(1 << 20))
        except BaseException:
            destino.unlink(missing_ok=True)  # o plano B espera a pasta vazia
            raise
    return [ArquivoObtido(destino, link, data_iso(recurso.get("dataUltimaAtualizacaoArquivo")))]


def _via_direto(fonte, pasta):
    url = ARTEFATO.format(id=fonte.params["produto_fnde"])
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        if r.headers.get("Content-Type", "").startswith("text/html"):
            raise _SemArquivo("o endereço devolveu uma página, não o arquivo")
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', r.headers.get("Content-Disposition", ""))
        nome = PurePosixPath(unquote(m[1]).replace("\\", "/")).name if m else ""
        if nome in ("", ".", ".."):
            raise _SemArquivo("resposta sem nome de arquivo")
        if not casa(fonte.params["recurso_contem"], nome):
            raise _SemArquivo(f"baixaria {nome!r}, esperado {fonte.params['recurso_contem']!r}")
        destino = pasta / nome
        try:
            with open(destino, "wb") as f:
                f.writelines(r.iter_content(1 << 20))
        except BaseException:
            destino.unlink(missing_ok=True)
            raise
    # a data do endpoint de metadados (artifact.updatedAt) difere da "Arquivo atualizado em" da pagina
    return [ArquivoObtido(destino, url, "", "via endereço direto do FNDE (não documentado)")]


def _esperar(d, condicao, passo):
    try:
        return WebDriverWait(d, ESPERA_S, poll_frequency=1).until(condicao)
    except TimeoutException as e:
        raise ExtracaoFalhou(f"página pública: tempo esgotado em '{passo}'") from e


def _plano_b(fonte, pasta: Path):
    p = fonte.params
    alvo = p["recurso_contem"]
    d = abrir_chromium(pasta)
    try:
        d.get(PAGINA.format(slug=slug(p["nome_conjunto"])))
        botoes = _esperar(d, lambda d: d.find_elements(By.CSS_SELECTOR, BOTAO_RECURSO), "recursos")
        # a lista fica num acordeao fechado: textContent em vez de .text, clique via JS
        botao = next((b for b in botoes if casa(alvo, b.find_element(By.XPATH, TITULO_RECURSO)
                                                .get_attribute("textContent"))), None)
        if not botao:
            raise ExtracaoFalhou(f"página pública: nenhum recurso com {alvo!r}")
        # o botao chama window.open; captura o link sem abrir aba (so o recurso escolhido e clicado)
        d.execute_script("window.__links = []; window.open = u => { window.__links.push(String(u)); };")
        d.execute_script("arguments[0].click()", botao)
        link = _esperar(d, lambda d: d.execute_script("return window.__links[0]"), "link do recurso")
        d.get(link)
        botao = _esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, EXPORTAR), "Exportar artefato")
        try:  # a data chega depois do botao ("Arquivo atualizado em: -"); sem ela, segue sem data
            ref = WebDriverWait(d, 15, poll_frequency=1).until(
                lambda d: data_iso(d.find_element(By.CSS_SELECTOR, ATUALIZADO).text))
        except TimeoutException:
            ref = ""
        antes = d.execute_script("return performance.getEntriesByType('resource').length")
        botao.click()
        try:
            baixado = esperar_download(pasta, DOWNLOAD_S)
        except TimeoutError as e:
            raise ExtracaoFalhou(f"página pública: {e}") from e
        novos = d.execute_script("return performance.getEntriesByType('resource').map(e => e.name)")
        url = next((u for u in reversed(novos[antes:]) if u.endswith("/artifact")), link)
    except WebDriverException as e:
        raise ExtracaoFalhou(f"página pública: navegador falhou ({e.msg})") from e
    finally:
        d.quit()
    if not casa(alvo, baixado.name):
        raise ExtracaoFalhou(f"página pública: baixou {baixado.name!r}, esperado {alvo!r}")
    return [ArquivoObtido(baixado, url, ref)]


def _motivo(e: Exception) -> str:
    """So a classe e o status: a mensagem de requests pode trazer o cabecalho com a chave."""
    if isinstance(e, _SemArquivo):
        return str(e)
    status = getattr(getattr(e, "response", None), "status_code", None)
    return f"{type(e).__name__} {status}" if status else type(e).__name__


def extrair(fonte, pasta: Path, agora: datetime):
    motivos = []
    if fonte.params.get("produto_fnde"):
        try:
            return _via_direto(fonte, pasta)
        except (requests.RequestException, _SemArquivo) as e:
            motivos.append(f"direto: {_motivo(e)}")
    chave = (os.environ.get("DADOS_GOV_CHAVE") or "").strip()
    if chave:
        try:
            return _via_api(fonte, pasta, chave)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError, _SemArquivo) as e:
            motivos.append(f"API: {_motivo(e)}")
    else:
        motivos.append("sem DADOS_GOV_CHAVE")
    motivo = "; ".join(motivos)
    try:
        obtidos = _plano_b(fonte, pasta)
    except ExtracaoFalhou as e:
        raise ExtracaoFalhou(f"{fonte.id}: {motivo}; plano B: {e}") from e
    if chave or len(motivos) > 1:
        print(f"{fonte.id}: {motivo}; plano B deu certo", file=sys.stderr)
    for o in obtidos:
        o.observacao = "via página pública"
    return obtidos


EXTRATORES["dados_gov"] = extrair
