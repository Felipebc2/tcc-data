"""Copia dos arquivos extraidos e do registro para o vault do Obsidian."""
import re
import shutil
from pathlib import Path, PurePosixPath

from tcc_data.fontes import Fonte
from tcc_data.registro import Extracao, ler

AVISO = "vault indisponível: cópia pulada"
INTRO = "Gerada automaticamente a partir de `registro_extracoes.csv`; última extração de cada base."


def copiar_para_vault(registro: Path, raiz: Path, vault: Path | None, fontes: list[Fonte]) -> list[str]:
    if vault is None or not Path(vault).is_dir():
        return [AVISO]
    vault = Path(vault)
    ids = {f.id for f in fontes if f.vault}
    copiados = []
    for r in ler(registro):
        if PurePosixPath(r.arquivo).is_absolute() or ".." in PurePosixPath(r.arquivo).parts:
            copiados.append(f"recusado (caminho inseguro): {r.arquivo}")
            continue
        destino = vault / r.arquivo
        origem = Path(raiz) / r.arquivo
        if r.base not in ids or destino.exists() or not origem.is_file():
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, destino)
        copiados.append(r.arquivo)
    shutil.copy2(registro, vault / "registro_extracoes.csv")
    return copiados


def _tamanho(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} MB".replace(".", ",")
    return f"{n / 1000:.1f} KB".replace(".", ",")


def atualizar_estado_atual(md: Path, registros: list[Extracao]) -> None:
    def chave(r: Extracao):  # no empate de extraido_em, o arquivo de dados ganha do ZIP da CGU
        return r.extraido_em, "/zip/" not in r.arquivo

    ultimas: dict[str, Extracao] = {}
    for r in registros:
        if r.base not in ultimas or chave(r) > chave(ultimas[r.base]):
            ultimas[r.base] = r
    linhas = ["| Base | Arquivo | Tamanho | Data de referência | Extraído em | Modo |", "|---|---|---|---|---|---|"]
    for r in ultimas.values():
        linhas.append(
            f"| {r.base} | `{r.arquivo}` | {_tamanho(r.tamanho_bytes)} | {r.data_referencia} | {r.extraido_em} | {r.modo} |"
        )
    corpo = f"## Estado atual\n\n{INTRO}\n\n" + "\n".join(linhas) + "\n\n"
    md = Path(md)
    texto = md.read_text(encoding="utf-8")
    novo, n = re.subn(r"^## Estado atual\n.*?(?=^## |\Z)", lambda _: corpo, texto, count=1, flags=re.MULTILINE | re.DOTALL)
    if n == 0:
        raise ValueError("seção '## Estado atual' não encontrada")
    md.write_text(novo, encoding="utf-8")
