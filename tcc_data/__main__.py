import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tcc_data.executar import executar_base
from tcc_data.fontes import carregar_fontes


def extrair(args) -> int:
    fontes = carregar_fontes(Path(os.environ.get("TCC_FONTES", "fontes.yaml")))
    if args.todas:
        alvo = [f for f in fontes if f.ativo]
    else:
        alvo = [f for f in fontes if f.id == args.base]
        if not alvo:
            print(f"base desconhecida: {args.base}", file=sys.stderr)
            raise SystemExit(2)
    raiz = Path(os.environ.get("TCC_DADOS", "dados"))
    falhou = False
    for f in alvo:
        try:
            agora = datetime.now(ZoneInfo("America/Sao_Paulo"))
            for r in executar_base(f, raiz, Path(args.registro), args.execucao, agora):
                print(f"{r.base}: {r.arquivo} ({r.tamanho_bytes} bytes) {r.observacao}".rstrip())
        except Exception as e:  # noqa: BLE001 - uma base falhar nao derruba as outras
            print(f"{f.id}: {e}", file=sys.stderr)
            falhou = True
    return 1 if falhou else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="tcc_data")
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extrair")
    g = e.add_mutually_exclusive_group(required=True)
    g.add_argument("--base")
    g.add_argument("--todas", action="store_true")
    e.add_argument("--execucao", default="cli")
    e.add_argument("--registro", default="registro/extracoes.csv")
    e.set_defaults(func=extrair)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
