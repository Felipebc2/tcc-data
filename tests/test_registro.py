from tcc_data.registro import (
    COLUNAS,
    Extracao,
    acrescentar,
    hash_no_mes,
    ler,
    sha256_arquivo,
)


def _ex(arquivo, sha):
    return Extracao(
        extraido_em="2026-12-01T03:00:05-03:00", base="b", orgao="o",
        url="http://x/" + arquivo, arquivo=arquivo, tamanho_bytes=3, sha256=sha,
        data_referencia="", modo="automatico", execucao="e1", observacao="",
    )


EX1, EX2 = _ex("a.csv", "aa"), _ex("b.csv", "bb")


def test_sha256_conhecido(tmp_path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"abc")
    assert sha256_arquivo(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_acrescentar_cria_cabecalho_e_preserva_linhas(tmp_path):
    reg = tmp_path / "extracoes.csv"
    acrescentar(reg, EX1)
    acrescentar(reg, EX2)
    assert reg.read_text().splitlines()[0] == ",".join(COLUNAS)
    assert ler(reg) == [EX1, EX2]


def test_ler_inexistente(tmp_path):
    assert ler(tmp_path / "nada.csv") == []


def test_hash_no_mes():
    assert hash_no_mes([EX1], EX1.base, EX1.extraido_em[:7], EX1.sha256) == EX1
    assert hash_no_mes([EX1], EX1.base, "2027-01", EX1.sha256) is None


def test_registro_commitado_e_valido():
    import csv
    import re
    from pathlib import Path, PurePosixPath

    reg = Path(__file__).resolve().parents[1] / "registro" / "extracoes.csv"
    with open(reg, newline="", encoding="utf-8") as f:
        leitor = csv.reader(f)
        assert tuple(next(leitor)) == COLUNAS
        linhas = [dict(zip(COLUNAS, r, strict=True)) for r in leitor]
    assert linhas
    for n, r in enumerate(linhas, start=2):
        assert r["modo"] in {"automatico", "manual"}, n
        if r["modo"] == "manual":
            assert r["execucao"] == "registro retroativo", n
        assert re.fullmatch(r"[0-9a-f]{64}", r["sha256"]), n
        assert re.fullmatch(r"\d+", r["tamanho_bytes"]), n
        assert re.fullmatch(r"(\d{4}-\d{2}-\d{2})?", r["data_referencia"]), n
        a = r["arquivo"]
        assert a and "\\" not in a and not PurePosixPath(a).is_absolute(), n
        assert ".." not in PurePosixPath(a).parts, n
