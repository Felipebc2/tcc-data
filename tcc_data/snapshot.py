"""Caminhos imutaveis dos snapshots."""
from datetime import datetime
from pathlib import Path


def pasta_snapshot(raiz: Path, orgao: str, agora: datetime) -> Path:
    return Path(raiz) / orgao / agora.strftime("%Y-%m")


def caminho_livre(pasta: Path, nome: str, agora: datetime) -> Path:
    destino = Path(pasta) / nome
    if not destino.exists():
        return destino
    sufixos = "".join(destino.suffixes)
    stem = destino.name[: len(destino.name) - len(sufixos)]
    return destino.with_name(f"{stem}_{agora.strftime('%Y%m%dT%H%M%S')}{sufixos}")
