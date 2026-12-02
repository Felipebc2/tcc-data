"""Fluxo de extracao de uma base: temporario -> hash -> snapshot imutavel -> registro."""
import shutil
from datetime import datetime
from pathlib import Path

from tcc_data.extratores import EXTRATORES, ArquivoObtido, ExtracaoFalhou  # noqa: F401
from tcc_data.fontes import Fonte
from tcc_data.registro import Extracao, acrescentar, hash_no_mes, ler, sha256_arquivo
from tcc_data.snapshot import caminho_livre, pasta_snapshot


def executar_base(
    fonte: Fonte, raiz: Path, registro: Path, execucao: str, agora: datetime
) -> list[Extracao]:
    if fonte.tipo not in EXTRATORES:
        raise ExtracaoFalhou(f"sem extrator registrado para o tipo {fonte.tipo!r}")
    raiz = Path(raiz)
    tmp = raiz / ".tmp" / fonte.id
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        obtidos = EXTRATORES[fonte.tipo](fonte, tmp, agora)
        pasta = pasta_snapshot(raiz, fonte.orgao, agora)
        registros = ler(registro)
        mes = agora.strftime("%Y-%m")
        linhas = []
        for o in obtidos:
            sha = sha256_arquivo(o.caminho)
            obs = o.observacao
            igual = hash_no_mes(registros + linhas, fonte.id, mes, sha)
            if igual:
                arquivo, tamanho = igual.arquivo, igual.tamanho_bytes
                obs = "sem mudança"
            else:
                tamanho = o.caminho.stat().st_size
                rel = o.caminho.relative_to(tmp)
                destino = caminho_livre(pasta, rel.as_posix(), agora)
                if destino != pasta / rel:
                    obs = f"{obs}; extração adicional" if obs else "extração adicional"
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(o.caminho, destino)
                arquivo = destino.relative_to(raiz).as_posix()
            linhas.append(Extracao(
                agora.isoformat(), fonte.id, fonte.orgao, o.url, arquivo, tamanho,
                sha, o.data_referencia, "automatico", execucao, obs,
            ))
        for linha in linhas:
            acrescentar(registro, linha)
        return linhas
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
