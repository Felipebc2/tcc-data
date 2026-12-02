
from tcc_data.__main__ import verificar
from tcc_data.registro import Extracao, acrescentar, sha256_arquivo


def _linha(arquivo, sha):
    return Extracao("2026-09-08", "b", "cgu", "https://x", arquivo, 1, sha, "", "manual", "t", "")


def test_verificar_ok(tmp_path):
    (tmp_path / "cgu").mkdir()
    f = tmp_path / "cgu" / "a.csv"
    f.write_text("x")
    reg = tmp_path / "r.csv"
    acrescentar(reg, _linha("cgu/a.csv", sha256_arquivo(f)))
    assert verificar(reg, tmp_path) == []


def test_verificar_aponta_hash_divergente_e_ausente(tmp_path):
    (tmp_path / "a.csv").write_text("x")
    reg = tmp_path / "r.csv"
    acrescentar(reg, _linha("a.csv", "0" * 64))
    acrescentar(reg, _linha("b.csv", "0" * 64))
    problemas = verificar(reg, tmp_path)
    assert len(problemas) == 2
    assert "a.csv" in problemas[0] and "b.csv" in problemas[1]
