"""Inventory of the bases in CGU's file repository (probe only; nothing is downloaded).

The candidates (inventario/candidatas_cgu.yaml) and the output CSV are data: their keys/columns
stay in Portuguese (conjunto, sufixo/sufixos, padrao = diario|mensal|anual).
"""
import csv
import sys
from pathlib import Path

from tcc_data.extractors import directFile
from tcc_data.extractors.directFile import ProbeError

URL = "https://dadosabertos-download.cgu.gov.br/PortalDaTransparencia/saida/{dataset}/{date}_{suffix}.zip"
WINDOW = {"diario": 15, "mensal": 4, "anual": 2}
COLUMNS = ["conjunto", "padrao", "disponivel", "data_arquivo", "tamanho_bytes", "url"]


def inventory(candidates, now, errors=None):
    """Errors (non-403, network failure) go to stderr and to `errors`; the candidate stays unavailable."""
    rows = []
    for c in candidates:
        pattern = c["padrao"]
        found, errorUrl = None, ""
        try:
            for suffix in c.get("sufixos") or [c["sufixo"]]:
                found = directFile.probeWithSize(
                    URL, {"dataset": c["conjunto"], "suffix": suffix}, now, WINDOW[pattern], pattern, True)
                if found:
                    break
        except ProbeError as e:
            found, errorUrl = None, e.url
            print(f"{c['conjunto']}: error {e}", file=sys.stderr)
            if errors is not None:
                errors.append(c["conjunto"])
        date, url, size = found or ("", errorUrl, None)
        rows.append({"conjunto": c["conjunto"], "padrao": pattern, "disponivel": bool(found),
                     "data_arquivo": date, "tamanho_bytes": "" if size is None else size, "url": url})
    return rows


def write(rows, output: Path):
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS)
        w.writeheader()
        w.writerows(rows)
