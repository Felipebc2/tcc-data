"""Exportacao de uma tabela de painel Power BI (Painel Correicao em Dados da CGU) via Selenium.

O Power BI nao tem API publica para o relatorio embutido: o extrator repete os cliques do autor
(Iniciar -> aba -> filtro do orgao -> menu do visual -> Export data -> .xlsx).
"""
import re
import time
import warnings
from collections import deque
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from selenium.common.exceptions import (
    StaleElementReferenceException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tcc_data.extratores import EXTRATORES, ArquivoObtido, ExtracaoFalhou
from tcc_data.navegador import abrir_chromium, esperar_download

# Seletores conferidos em 02/12/2026 (Chrome 158 headless, --lang=en-US).
IFRAME = "iframe[src*='app.powerbi.com']"
NAVEGACAO = '[aria-label^="Page navigation"]'  # botoes de pagina; o texto e o nome da aba em caixa alta
VISUAL = ".visualContainer"
SLICER_ORGAO = '.slicer-dropdown-menu[aria-label="Descrição Ministério"]'  # "MINISTÉRIO/SECRETARIA"
POPUP_SLICER = ".slicer-dropdown-popup"
BUSCA_SLICER = "input.searchInput"
ITEM_SLICER = ".slicerItemContainer"
MAIS_OPCOES = "[data-testid=visual-more-options-btn]"
EXPORTAR = '[data-testid="pbimenu-item.Export data"]'
CONFIRMAR = "[role=dialog] [data-testid=export-btn]"  # padrao: "Data with current layout", .xlsx
DIA_REFERENCIA = re.compile(r"Dia de refer[êe]ncia\s*>>\s*(\d{1,2})/(\d{1,2})/(\d{4})")  # M/D/AAAA
AVISO_TRUNCADO = "Exported data exceeded the allowed volume"

ESPERA_S = 90
DOWNLOAD_S = 300


def rodape(xlsx: Path) -> str:
    """Texto das ultimas 20 linhas de cada aba (onde o Power BI poe filtros e avisos)."""
    with warnings.catch_warnings():  # o XLSX do Power BI nao traz estilo padrao
        warnings.simplefilter("ignore", UserWarning)
        wb = load_workbook(xlsx, read_only=True)
    try:
        return "\n".join(str(c) for ws in wb.worksheets
                         for linha in deque(ws.iter_rows(values_only=True), maxlen=20)
                         for c in linha if c is not None)
    finally:
        wb.close()


def exportacao_truncada(xlsx: Path) -> bool:
    return AVISO_TRUNCADO in rodape(xlsx)


def dia_referencia(texto: str) -> str:
    m = DIA_REFERENCIA.search(texto)
    if not m:
        return ""
    mes, dia, ano = (int(g) for g in m.groups())
    try:
        return datetime(ano, mes, dia).strftime("%Y-%m-%d")
    except ValueError:
        return ""


def _esperar(d, condicao, passo):
    try:
        return WebDriverWait(d, ESPERA_S, poll_frequency=1,
                             ignored_exceptions=[StaleElementReferenceException]).until(condicao)
    except TimeoutException as e:
        raise ExtracaoFalhou(f"painel: tempo esgotado em '{passo}'") from e


def _clicar(d, elemento):
    ActionChains(d).move_to_element(elemento).click().perform()


def _texto(e):
    return (e.get_attribute("textContent") or "").strip()


def _ir_para_aba(d, aba):
    def botao(d):
        return next((b for b in d.find_elements(By.CSS_SELECTOR, NAVEGACAO)
                     if _texto(b).endswith(aba.upper())), None)
    # capa: um unico botao de navegacao (INICIAR), sem texto
    _esperar(d, lambda d: d.find_elements(By.CSS_SELECTOR, NAVEGACAO), "capa")
    if not botao(d):
        _clicar(d, d.find_element(By.CSS_SELECTOR, NAVEGACAO))
    _clicar(d, _esperar(d, botao, f"aba {aba}"))


def _filtrar_orgao(d, orgao):
    menu = _esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, SLICER_ORGAO), "filtro de órgão")
    _clicar(d, menu)
    popup = _esperar(d, lambda d: next((p for p in d.find_elements(By.CSS_SELECTOR, POPUP_SLICER)
                                        if p.is_displayed()), None), "lista do filtro")
    popup.find_element(By.CSS_SELECTOR, BUSCA_SLICER).send_keys(orgao)
    item = _esperar(d, lambda d: next((i for i in popup.find_elements(By.CSS_SELECTOR, ITEM_SLICER)
                                       if i.get_attribute("title") == orgao), None),
                    f"item {orgao!r} no filtro")
    item.click()
    _esperar(d, lambda d: item.get_attribute("aria-checked") == "true", "seleção do filtro")
    _clicar(d, menu)  # fecha a lista
    _esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, SLICER_ORGAO).text == orgao,
             "filtro aplicado")


def _tabela(d, titulo):
    """O titulo e uma caixa de texto; a tabela e o primeiro visual grande logo abaixo dela."""
    visuais = d.find_elements(By.CSS_SELECTOR, VISUAL)
    caixa = next((v for v in visuais if _texto(v).casefold().endswith(titulo.casefold())), None)
    if not caixa:
        return None
    abaixo = [v for v in visuais if v.rect["y"] > caixa.rect["y"] + 10 and v.rect["height"] > 200]
    return min(abaixo, key=lambda v: v.rect["y"], default=None)


def _exportar(d, titulo):
    tabela = _esperar(d, lambda d: _tabela(d, titulo), f"tabela {titulo!r}")
    ActionChains(d).move_to_element(tabela).perform()
    host = tabela.find_element(By.XPATH, "./ancestor::visual-container[1]")
    _clicar(d, _esperar(d, lambda d: host.find_element(By.CSS_SELECTOR, MAIS_OPCOES), "menu (…)"))
    _esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, EXPORTAR), "Export data").click()
    _esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, CONFIRMAR), "botão Export").click()


def extrair(fonte, pasta: Path, agora: datetime):
    p = fonte.params
    d = abrir_chromium(pasta)
    try:
        d.set_window_size(1600, 4000)  # tabelas fora da tela nao sao renderizadas
        d.get(p["url"])
        d.switch_to.frame(_esperar(d, lambda d: d.find_element(By.CSS_SELECTOR, IFRAME), "iframe"))
        _ir_para_aba(d, p["aba"])
        _filtrar_orgao(d, p["filtro_orgao"])
        time.sleep(5)  # ponytail: a tabela redesenha apos o filtro sem sinal no DOM; o rodape confere
        ref = dia_referencia(d.find_element(By.TAG_NAME, "body").get_attribute("textContent"))
        _exportar(d, p["tabela"])
        try:
            baixado = esperar_download(pasta, DOWNLOAD_S)
        except TimeoutError as e:
            raise ExtracaoFalhou(f"{fonte.id}: {e}") from e
    except WebDriverException as e:
        raise ExtracaoFalhou(f"{fonte.id}: navegador falhou ({e.msg})") from e
    finally:
        d.quit()
    destino = baixado.rename(pasta / p["nome_arquivo"])
    filtros = rodape(destino)
    if p["filtro_orgao"] not in filtros:
        raise ExtracaoFalhou(f"{fonte.id}: o filtro {p['filtro_orgao']!r} não consta do rodapé")
    obs = "truncado" if AVISO_TRUNCADO in filtros else ""
    return [ArquivoObtido(destino, p["url"], ref, obs)]


EXTRATORES["painel_powerbi"] = extrair
