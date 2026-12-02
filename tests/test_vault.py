import pytest

from tcc_data.fontes import Fonte
from tcc_data.registro import Extracao, acrescentar
from tcc_data.vault import AVISO, atualizar_estado_atual, copiar_para_vault


def _r(base, arquivo, em="2026-10-26", tam=1500):
    return Extracao(em, base, "cgu", "u", arquivo, tam, "h", "2026-10-26", "manual", "t", "")


def _fonte(id, vault):
    return Fonte(id, "cgu", "arquivo_direto", True, vault, {})


@pytest.fixture
def cenario(tmp_path):
    raiz, vault = tmp_path / "dados", tmp_path / "vault"
    vault.mkdir()
    reg = tmp_path / "r.csv"
    for base, nome in [("a", "cgu/2026-10/a.csv"), ("b", "cgu/2026-10/b.csv"), ("solto", "cgu/2026-10/s.csv")]:
        (raiz / "cgu/2026-10").mkdir(parents=True, exist_ok=True)
        (raiz / nome).write_text(base)
        acrescentar(reg, _r(base, nome))
    return raiz, vault, reg, [_fonte("a", True), _fonte("b", False)]


def test_copia_so_bases_do_vault(cenario):
    raiz, vault, reg, fontes = cenario
    assert copiar_para_vault(reg, raiz, vault, fontes) == ["cgu/2026-10/a.csv"]
    assert (vault / "cgu/2026-10/a.csv").read_text() == "a"
    assert not (vault / "cgu/2026-10/b.csv").exists()
    assert not (vault / "cgu/2026-10/s.csv").exists()
    assert (vault / "registro_extracoes.csv").read_text() == reg.read_text()


def test_nao_sobrescreve_no_vault(cenario):
    raiz, vault, reg, fontes = cenario
    (vault / "cgu/2026-10").mkdir(parents=True)
    (vault / "cgu/2026-10/a.csv").write_text("original")
    assert copiar_para_vault(reg, raiz, vault, fontes) == []
    assert (vault / "cgu/2026-10/a.csv").read_text() == "original"


def test_vault_ausente_pula_com_aviso(cenario, tmp_path):
    raiz, _, reg, fontes = cenario
    assert copiar_para_vault(reg, raiz, None, fontes) == [AVISO]
    assert copiar_para_vault(reg, raiz, tmp_path / "nao_existe", fontes) == [AVISO]


def test_estado_atual_troca_so_a_secao(tmp_path):
    md = tmp_path / "Datasets.md"
    md.write_text("# T\n\nantes\n\n## Estado atual\n\n| velha |\n\n## Outra\n\ndepois\n")
    regs = [
        _r("a", "cgu/a1.csv", "2026-09-08", 1000),
        _r("a", "cgu/a2.csv", "2026-12-01T03:00:05-03:00", 32_400_000),
        _r("b", "cgu/b.csv", "2026-10-26", 626_000),
    ]
    atualizar_estado_atual(md, regs)
    t = md.read_text()
    assert t.startswith("# T\n\nantes\n\n## Estado atual\n")
    assert t.endswith("## Outra\n\ndepois\n")
    assert "velha" not in t and "a1.csv" not in t
    assert "| a | `cgu/a2.csv` | 32,4 MB |" in t
    assert "| b | `cgu/b.csv` | 626,0 KB |" in t


def test_estado_atual_no_empate_mostra_o_csv_nao_o_zip(tmp_path):
    md = tmp_path / "Datasets.md"
    md.write_text("## Estado atual\n\n| velha |\n")
    em = "2026-12-02T13:01:58.912544-03:00"
    atualizar_estado_atual(md, [_r("ceis", "cgu/2026-12/zip/20261202_CEIS.zip", em),
                                _r("ceis", "cgu/2026-12/20261202_CEIS.csv", em)])
    t = md.read_text()
    assert "`cgu/2026-12/20261202_CEIS.csv`" in t and ".zip" not in t


@pytest.mark.parametrize("arquivo", ["/etc/passwd", "../fora.csv"])
def test_recusa_caminho_inseguro_do_registro(tmp_path, arquivo):
    raiz, vault = tmp_path / "dados", tmp_path / "v" / "vault"
    raiz.mkdir()
    vault.mkdir(parents=True)
    (tmp_path / "fora.csv").write_text("x")  # raiz/../fora.csv existe; vault/../fora.csv nao pode surgir
    reg = tmp_path / "r.csv"
    acrescentar(reg, _r("a", arquivo))
    assert copiar_para_vault(reg, raiz, vault, [_fonte("a", True)]) == [f"recusado (caminho inseguro): {arquivo}"]
    assert not (tmp_path / "v" / "fora.csv").exists()
