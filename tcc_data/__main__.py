import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tcc_data.registry import read, registryLock, sha256File
from tcc_data.runner import runSource
from tcc_data.sources import loadSources
from tcc_data.vault import copyToVault, updateCurrentState

REGISTRY = "registro/extracoes.csv"


def extract(args) -> int:
    sources = loadSources(Path(os.environ.get("TCC_SOURCES", "sources.yaml")))
    if args.all:
        targets = [s for s in sources if s.active]
    else:
        targets = [s for s in sources if s.id == args.base]
        if not targets:
            print(f"unknown base: {args.base}", file=sys.stderr)
            raise SystemExit(2)
    root = Path(os.environ.get("TCC_DADOS", "dados"))
    failed = False
    for s in targets:
        try:
            now = datetime.now(ZoneInfo("America/Sao_Paulo"))
            for r in runSource(s, root, Path(args.registry), args.run, now):
                print(f"{r.base}: {r.file} ({r.sizeBytes} bytes) {r.note}".rstrip())
        except Exception as e:  # noqa: BLE001 - one base failing does not bring down the others
            print(f"{s.id}: {e}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


def verify(registry: Path, root: Path) -> list[str]:
    problems = []
    for r in read(registry):
        f = Path(root) / r.file
        if not f.is_file():
            problems.append(f"missing: {r.file}")
        elif sha256File(f) != r.sha256:
            problems.append(f"hash mismatch: {r.file}")
    return problems


def _verify(args) -> int:
    problems = verify(Path(args.registry), Path(args.root))
    for p in problems:
        print(p)
    if not problems:
        print(f"ok: {len(read(Path(args.registry)))} files checked")
    return 1 if problems else 0


def _vault(args) -> int:
    sources = loadSources(Path(os.environ.get("TCC_SOURCES", "sources.yaml")))
    root = Path(os.environ.get("TCC_DADOS", "dados"))
    v = os.environ.get("TCC_VAULT_DATASETS")
    vault = Path(v) if v else None
    with registryLock(Path(args.registry)):
        output = copyToVault(Path(args.registry), root, vault, sources)
        for line in output:
            print(line)
        if vault and vault.is_dir() and (vault / "Datasets.md").is_file():
            updateCurrentState(vault / "Datasets.md", read(Path(args.registry)))
    return 0


def _cguInventory(args) -> int:
    import yaml

    from tcc_data.cguInventory import inventory, write

    candidates = yaml.safe_load(Path(args.candidates).read_text(encoding="utf-8"))
    errors = []
    rows = inventory(candidates, datetime.now(ZoneInfo("America/Sao_Paulo")), errors)
    write(rows, Path(args.output))
    ok = sum(r["disponivel"] for r in rows)
    print(f"{ok} available / {len(rows) - ok - len(errors)} missing (403) / "
          f"{len(errors)} errors -> {args.output}")
    return 1 if errors else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tcc_data")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="extract one base or all active ones")
    g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--base", help="base id from sources.yaml")
    g.add_argument("--all", action="store_true", help="every active base")
    e.add_argument("--run", default="cli", help="value of the registry's execucao column")
    e.add_argument("--registry", default=REGISTRY)
    e.set_defaults(func=extract)
    v = sub.add_parser("verify", help="check the registry's hashes against a folder")
    v.add_argument("--root", required=True, help="folder holding the snapshots (dados or the vault)")
    v.add_argument("--registry", default=REGISTRY)
    v.set_defaults(func=_verify)
    w = sub.add_parser("vault", help="copy files and registry to the vault (TCC_VAULT_DATASETS)")
    w.add_argument("--registry", default=REGISTRY)
    w.set_defaults(func=_vault)
    i = sub.add_parser("cguInventory", help="probe CGU's file repository (downloads nothing)")
    i.add_argument("--output", required=True)
    i.add_argument("--candidates", default="inventario/candidatas_cgu.yaml")
    i.set_defaults(func=_cguInventory)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
