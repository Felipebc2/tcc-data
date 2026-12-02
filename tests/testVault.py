import pytest

from tcc_data.registry import Extraction, append
from tcc_data.sources import Source
from tcc_data.vault import WARNING, copyToVault, updateCurrentState


def _r(base, file, at="2026-10-26", size=1500):
    return Extraction(at, base, "cgu", "u", file, size, "h", "2026-10-26", "manual", "t", "")


def _source(id, vault):
    return Source(id, "cgu", "directFile", True, vault, {})


@pytest.fixture
def scenario(tmp_path):
    root, vault = tmp_path / "dados", tmp_path / "vault"
    vault.mkdir()
    reg = tmp_path / "r.csv"
    for base, name in [("a", "cgu/2026-10/a.csv"), ("b", "cgu/2026-10/b.csv"), ("loose", "cgu/2026-10/s.csv")]:
        (root / "cgu/2026-10").mkdir(parents=True, exist_ok=True)
        (root / name).write_text(base)
        append(reg, _r(base, name))
    return root, vault, reg, [_source("a", True), _source("b", False)]


def testCopiesOnlyVaultBases(scenario):
    root, vault, reg, sources = scenario
    assert copyToVault(reg, root, vault, sources) == ["cgu/2026-10/a.csv"]
    assert (vault / "cgu/2026-10/a.csv").read_text() == "a"
    assert not (vault / "cgu/2026-10/b.csv").exists()
    assert not (vault / "cgu/2026-10/s.csv").exists()
    assert (vault / "registro_extracoes.csv").read_text() == reg.read_text()


def testDoesNotOverwriteInVault(scenario):
    root, vault, reg, sources = scenario
    (vault / "cgu/2026-10").mkdir(parents=True)
    (vault / "cgu/2026-10/a.csv").write_text("original")
    assert copyToVault(reg, root, vault, sources) == []
    assert (vault / "cgu/2026-10/a.csv").read_text() == "original"


def testMissingVaultSkipsWithWarning(scenario, tmp_path):
    root, _, reg, sources = scenario
    assert copyToVault(reg, root, None, sources) == [WARNING]
    assert copyToVault(reg, root, tmp_path / "does_not_exist", sources) == [WARNING]


def testCurrentStateReplacesOnlyTheSection(tmp_path):
    md = tmp_path / "Datasets.md"
    md.write_text("# T\n\nantes\n\n## Estado atual\n\n| velha |\n\n## Outra\n\ndepois\n")
    rows = [
        _r("a", "cgu/a1.csv", "2026-09-08", 1000),
        _r("a", "cgu/a2.csv", "2026-12-01T03:00:05-03:00", 32_400_000),
        _r("b", "cgu/b.csv", "2026-10-26", 626_000),
    ]
    updateCurrentState(md, rows)
    t = md.read_text()
    assert t.startswith("# T\n\nantes\n\n## Estado atual\n")
    assert t.endswith("## Outra\n\ndepois\n")
    assert "velha" not in t and "a1.csv" not in t
    assert "| a | `cgu/a2.csv` | 32,4 MB |" in t
    assert "| b | `cgu/b.csv` | 626,0 KB |" in t


def testCurrentStateOnTieShowsCsvNotZip(tmp_path):
    md = tmp_path / "Datasets.md"
    md.write_text("## Estado atual\n\n| velha |\n")
    at = "2026-12-02T13:01:58.912544-03:00"
    updateCurrentState(md, [_r("ceis", "cgu/2026-12/zip/20261202_CEIS.zip", at),
                            _r("ceis", "cgu/2026-12/20261202_CEIS.csv", at)])
    t = md.read_text()
    assert "`cgu/2026-12/20261202_CEIS.csv`" in t and ".zip" not in t


@pytest.mark.parametrize("file", ["/etc/passwd", "../outside.csv"])
def testRefusesUnsafeRegistryPath(tmp_path, file):
    root, vault = tmp_path / "dados", tmp_path / "v" / "vault"
    root.mkdir()
    vault.mkdir(parents=True)
    (tmp_path / "outside.csv").write_text("x")  # root/../outside.csv exists; vault/../outside.csv must not appear
    reg = tmp_path / "r.csv"
    append(reg, _r("a", file))
    assert copyToVault(reg, root, vault, [_source("a", True)]) == [f"refused (unsafe path): {file}"]
    assert not (tmp_path / "v" / "outside.csv").exists()
