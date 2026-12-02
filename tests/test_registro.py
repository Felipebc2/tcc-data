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
