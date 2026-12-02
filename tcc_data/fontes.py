from dataclasses import dataclass
from pathlib import Path

import yaml

TIPOS = {"arquivo_direto", "dados_gov", "painel_powerbi"}
CHAVES = ("id", "orgao", "tipo", "ativo", "vault", "params")


@dataclass(frozen=True)
class Fonte:
    id: str
    orgao: str
    tipo: str
    ativo: bool
    vault: bool
    params: dict


def carregar_fontes(caminho: Path) -> list[Fonte]:
    itens = (yaml.safe_load(Path(caminho).read_text(encoding="utf-8")) or {}).get("fontes") or []
    fontes, vistos = [], set()
    for i, item in enumerate(itens):
        nome = item.get("id", f"indice {i}")
        faltam = [k for k in CHAVES if k not in item]
        if faltam:
            raise ValueError(f"fonte {nome}: chave(s) ausente(s): {', '.join(faltam)}")
        if item["tipo"] not in TIPOS:
            raise ValueError(f"fonte {nome}: tipo invalido {item['tipo']!r}")
        if item["id"] in vistos:
            raise ValueError(f"fonte {nome}: id duplicado")
        vistos.add(item["id"])
        fontes.append(Fonte(**{k: item[k] for k in CHAVES}))
    return fontes
