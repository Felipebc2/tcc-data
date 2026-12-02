"""Arquivos ZIP datados no repositorio da CGU (substitui Datasets/baixar.sh)."""
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import PurePosixPath, PureWindowsPath

import requests

from tcc_data import USER_AGENT
from tcc_data.extratores import EXTRATORES, ArquivoObtido, ExtracaoFalhou

PAUSA_S = 2
TIMEOUT = 60


_FORMATOS = {"diario": "%Y%m%d", "mensal": "%Y%m", "anual": "%Y"}


def _data_anterior(agora, padrao, i):
    if padrao == "diario":
        return agora - timedelta(days=i)
    if padrao == "mensal":
        m = agora.year * 12 + agora.month - 1 - i
        return agora.replace(year=m // 12, month=m % 12 + 1, day=1)
    return agora.replace(year=agora.year - i, month=1, day=1)


class ErroSondagem(Exception):
    def __init__(self, motivo, url):
        super().__init__(motivo)
        self.url = url


def sondar_com_tamanho(url_modelo, params, agora, ate, padrao="diario", estrito=False):
    """Como sondar, mas devolve (data, url, tamanho_bytes|None); `ate` em dias/meses/anos.

    estrito: status fora de 200/206/403 e falhas de rede levantam ErroSondagem."""
    for i in range(ate + 1):
        if i:
            time.sleep(PAUSA_S)
        data = _data_anterior(agora, padrao, i).strftime(_FORMATOS[padrao])
        url = url_modelo.format(**{**params, "data": data})
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"},
                             timeout=TIMEOUT, stream=True)
        except requests.RequestException as e:
            if estrito:
                raise ErroSondagem(type(e).__name__, url) from e
            raise
        r.close()
        if estrito and r.status_code not in (200, 206, 403):
            raise ErroSondagem(str(r.status_code), url)
        if r.status_code in (200, 206):
            total = r.headers.get("Content-Range", "").rpartition("/")[2]
            return data, url, int(total) if total.isdigit() else None
    return None


def sondar(url_modelo, params, agora, dias):
    """Data mais recente (AAAAMMDD, url) cujo arquivo existe (200/206), ou None."""
    achado = sondar_com_tamanho(url_modelo, params, agora, dias)
    return achado[:2] if achado else None


def _extrair_zip(caminho, pasta):
    with zipfile.ZipFile(caminho) as z:
        membros = [m for m in z.infolist() if not m.is_dir()]
        for m in membros:
            nome = m.filename
            if (PurePosixPath(nome).is_absolute() or PureWindowsPath(nome).is_absolute()
                    or ".." in PurePosixPath(nome.replace("\\", "/")).parts):
                raise ExtracaoFalhou(f"ZIP com caminho inseguro: {nome}")
        z.extractall(pasta, members=membros)
    return [pasta / m.filename for m in membros]


def extrair(fonte, pasta, agora: datetime):
    p = fonte.params
    achado = sondar(p["url"], p, agora, p["dias_sondagem"])
    if not achado:
        raise ExtracaoFalhou(f"{fonte.id}: nenhum arquivo nos últimos {p['dias_sondagem']} dias")
    data, url = achado
    time.sleep(PAUSA_S)
    destino = pasta / "zip" / url.rsplit("/", 1)[1]
    destino.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, stream=True) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            f.writelines(r.iter_content(1 << 20))
    try:
        arquivos = _extrair_zip(destino, pasta)
    except zipfile.BadZipFile as e:
        raise ExtracaoFalhou(f"{fonte.id}: ZIP inválido ({e})") from e
    ref = f"{data[:4]}-{data[4:6]}-{data[6:]}"
    return [ArquivoObtido(c, url, ref) for c in [destino, *arquivos]]


EXTRATORES["arquivo_direto"] = extrair
