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
    base = f"{stem}_{agora.strftime('%Y%m%dT%H%M%S')}"
    candidato = destino.with_name(f"{base}{sufixos}")
    n = 2
    while candidato.exists():
        candidato = destino.with_name(f"{base}_{n}{sufixos}")
        n += 1
    return candidato
