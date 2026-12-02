from tcc_data.__main__ import verify
from tcc_data.registry import Extraction, append, sha256File


def _row(file, sha):
    return Extraction("2026-09-08", "b", "cgu", "https://x", file, 1, sha, "", "manual", "t", "")


def testVerifyOk(tmp_path):
    (tmp_path / "cgu").mkdir()
    f = tmp_path / "cgu" / "a.csv"
    f.write_text("x")
    reg = tmp_path / "r.csv"
    append(reg, _row("cgu/a.csv", sha256File(f)))
    assert verify(reg, tmp_path) == []


def testVerifyPointsMismatchedHashAndMissing(tmp_path):
    (tmp_path / "a.csv").write_text("x")
    reg = tmp_path / "r.csv"
    append(reg, _row("a.csv", "0" * 64))
    append(reg, _row("b.csv", "0" * 64))
    problems = verify(reg, tmp_path)
    assert len(problems) == 2
    assert "a.csv" in problems[0] and "b.csv" in problems[1]
