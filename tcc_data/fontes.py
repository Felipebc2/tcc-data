from dataclasses import dataclass


@dataclass(frozen=True)
class Fonte:
    id: str
    orgao: str
    tipo: str
    ativo: bool
    vault: bool
    params: dict
