"""Copy of the extracted files and of the registry to the Obsidian vault."""
import re
import shutil
from pathlib import Path, PurePosixPath

from tcc_data.registry import Extraction, read
from tcc_data.sources import Source

WARNING = "vault unavailable: copy skipped"
# Vault note text: stays in Portuguese.
INTRO = "Gerada automaticamente a partir de `registro_extracoes.csv`; última extração de cada base."


def copyToVault(registry: Path, root: Path, vault: Path | None, sources: list[Source]) -> list[str]:
    if vault is None or not Path(vault).is_dir():
        return [WARNING]
    vault = Path(vault)
    ids = {s.id for s in sources if s.vault}
    copied = []
    for r in read(registry):
        if PurePosixPath(r.file).is_absolute() or ".." in PurePosixPath(r.file).parts:
            copied.append(f"refused (unsafe path): {r.file}")
            continue
        target = vault / r.file
        origin = Path(root) / r.file
        if r.base not in ids or target.exists() or not origin.is_file():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origin, target)
        copied.append(r.file)
    shutil.copy2(registry, vault / "registro_extracoes.csv")
    return copied


def _size(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} MB".replace(".", ",")
    return f"{n / 1000:.1f} KB".replace(".", ",")


def updateCurrentState(md: Path, rows: list[Extraction]) -> None:
    def key(r: Extraction):  # on an extractedAt tie, the data file wins over the CGU ZIP
        return r.extractedAt, "/zip/" not in r.file

    latest: dict[str, Extraction] = {}
    for r in rows:
        if r.base not in latest or key(r) > key(latest[r.base]):
            latest[r.base] = r
    lines = ["| Base | Arquivo | Tamanho | Data de referência | Extraído em | Modo |", "|---|---|---|---|---|---|"]
    for r in latest.values():
        lines.append(
            f"| {r.base} | `{r.file}` | {_size(r.sizeBytes)} | {r.referenceDate} | {r.extractedAt} | {r.mode} |"
        )
    body = f"## Estado atual\n\n{INTRO}\n\n" + "\n".join(lines) + "\n\n"
    md = Path(md)
    text = md.read_text(encoding="utf-8")
    new, n = re.subn(r"^## Estado atual\n.*?(?=^## |\Z)", lambda _: body, text, count=1, flags=re.MULTILINE | re.DOTALL)
    if n == 0:
        raise ValueError("section '## Estado atual' not found")
    md.write_text(new, encoding="utf-8")
