import argparse
import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from tcc_data.executar import executar_base
from tcc_data.fontes import carregar_fontes
from tcc_data.registro import ler, sha256_arquivo
from tcc_data.vault import atualizar_estado_atual, copiar_para_vault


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


def verificar(registro: Path, raiz: Path) -> list[str]:
    problemas = []
    for r in ler(registro):
        f = Path(raiz) / r.arquivo
        if not f.is_file():
            problemas.append(f"ausente: {r.arquivo}")
        elif sha256_arquivo(f) != r.sha256:
            problemas.append(f"hash diferente: {r.arquivo}")
    return problemas


def _verificar(args) -> int:
    problemas = verificar(Path(args.registro), Path(args.raiz))
    for p in problemas:
        print(p)
    if not problemas:
        print(f"ok: {len(ler(Path(args.registro)))} arquivos conferidos")
    return 1 if problemas else 0


def _vault(args) -> int:
    fontes = carregar_fontes(Path(os.environ.get("TCC_FONTES", "fontes.yaml")))
    raiz = Path(os.environ.get("TCC_DADOS", "dados"))
    v = os.environ.get("TCC_VAULT_DATASETS")
    vault = Path(v) if v else None
    saida = copiar_para_vault(Path(args.registro), raiz, vault, fontes)
    for linha in saida:
        print(linha)
    if vault and vault.is_dir() and (vault / "Datasets.md").is_file():
        atualizar_estado_atual(vault / "Datasets.md", ler(Path(args.registro)))
    return 0


def _inventario(args) -> int:
    import yaml

    from tcc_data.inventario_cgu import gravar, inventariar

    candidatas = yaml.safe_load(Path(args.candidatas).read_text(encoding="utf-8"))
    erros = []
    linhas = inventariar(candidatas, datetime.now(ZoneInfo("America/Sao_Paulo")), erros)
    gravar(linhas, Path(args.saida))
    ok = sum(l["disponivel"] for l in linhas)
    print(f"{ok} disponiveis / {len(linhas) - ok - len(erros)} ausentes (403) / "
          f"{len(erros)} erros -> {args.saida}")
    return 1 if erros else 0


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
    v = sub.add_parser("verificar")
    v.add_argument("--raiz", required=True)
    v.add_argument("--registro", default="registro/extracoes.csv")
    v.set_defaults(func=_verificar)
    w = sub.add_parser("vault")
    w.add_argument("--registro", default="registro/extracoes.csv")
    w.set_defaults(func=_vault)
    i = sub.add_parser("inventario-cgu")
    i.add_argument("--saida", required=True)
    i.add_argument("--candidatas", default="inventario/candidatas_cgu.yaml")
    i.set_defaults(func=_inventario)
    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
