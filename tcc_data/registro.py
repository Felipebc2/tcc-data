"""Registro append-only das extracoes (CSV) com SHA-256."""
import csv
import hashlib
from dataclasses import astuple, dataclass, fields
from pathlib import Path

COLUNAS = (
    "extraido_em", "base", "orgao", "url", "arquivo", "tamanho_bytes",
    "sha256", "data_referencia", "modo", "execucao", "observacao",
)


@dataclass(frozen=True)
class Extracao:
    extraido_em: str
    base: str
    orgao: str
    url: str
    arquivo: str
    tamanho_bytes: int
    sha256: str
    data_referencia: str
    modo: str
    execucao: str
    observacao: str


assert tuple(f.name for f in fields(Extracao)) == COLUNAS


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def ler(caminho: Path) -> list[Extracao]:
    if not Path(caminho).exists():
        return []
    with open(caminho, newline="", encoding="utf-8") as f:
        return [
            Extracao(**{**r, "tamanho_bytes": int(r["tamanho_bytes"])})
            for r in csv.DictReader(f)
        ]


def acrescentar(caminho: Path, extracao: Extracao) -> None:
    caminho = Path(caminho)
    novo = not caminho.exists()
    with open(caminho, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if novo:
            w.writerow(COLUNAS)
        w.writerow(astuple(extracao))


def hash_no_mes(registros: list[Extracao], base: str, mes: str, sha256: str) -> Extracao | None:
    for r in registros:
        if r.base == base and r.extraido_em[:7] == mes and r.sha256 == sha256:
            return r
    return None
