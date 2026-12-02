"""Extratores registrados por tipo: extrair(fonte, pasta_temporaria, agora) -> list[ArquivoObtido]."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tcc_data.fontes import Fonte


@dataclass
class ArquivoObtido:
    caminho: Path
    url: str
    data_referencia: str = ""
    observacao: str = ""


class ExtracaoFalhou(Exception):
    pass


EXTRATORES: dict[str, Callable[[Fonte, Path, datetime], list[ArquivoObtido]]] = {}


from . import arquivo_direto, dados_gov, painel_powerbi  # noqa: F401
