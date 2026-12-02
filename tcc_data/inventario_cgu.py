"""Inventario das bases do repositorio de arquivos da CGU (so sonda; nada e baixado)."""
import csv
import sys
from pathlib import Path

from tcc_data.extratores import arquivo_direto
from tcc_data.extratores.arquivo_direto import ErroSondagem

URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/{conjunto}/{data}_{sufixo}.zip"
JANELA = {"diario": 15, "mensal": 4, "anual": 2}
COLUNAS = ["conjunto", "padrao", "disponivel", "data_arquivo", "tamanho_bytes", "url"]


def inventariar(candidatas, agora, erros=None):
    """Erros (nao-403, falha de rede) vao para stderr e para `erros`; o candidato segue como indisponivel."""
    linhas = []
    for c in candidatas:
        padrao = c["padrao"]
        achado, erro_url = None, ""
        try:
            for sufixo in c.get("sufixos") or [c["sufixo"]]:
                achado = arquivo_direto.sondar_com_tamanho(
                    URL, {**c, "sufixo": sufixo}, agora, JANELA[padrao], padrao, True)
                if achado:
                    break
        except ErroSondagem as e:
            achado, erro_url = None, e.url
            print(f"{c['conjunto']}: erro {e}", file=sys.stderr)
            if erros is not None:
                erros.append(c["conjunto"])
        data, url, tam = achado or ("", erro_url, None)
        linhas.append({"conjunto": c["conjunto"], "padrao": padrao, "disponivel": bool(achado),
                       "data_arquivo": data, "tamanho_bytes": "" if tam is None else tam, "url": url})
    return linhas


def gravar(linhas, saida: Path):
    saida.parent.mkdir(parents=True, exist_ok=True)
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUNAS)
        w.writeheader()
        w.writerows(linhas)
