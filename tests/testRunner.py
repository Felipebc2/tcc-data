from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from tcc_data import runner
from tcc_data.registry import read
from tcc_data.runner import FetchedFile, runSource
from tcc_data.sources import Source

NOW = datetime(2026, 12, 1, 4, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
SOURCE = Source("x", "cgu", "http", True, True, {})


def use(monkeypatch, content):
    def extract(source, folder, now):
        f = folder / "x.csv"
        f.write_text(content)
        return [FetchedFile(f, "http://u/x.csv", "2026-11-30")]

    monkeypatch.setitem(runner.EXTRACTORS, "http", extract)


def run(tmp_path):
    return runSource(SOURCE, tmp_path, tmp_path / "reg.csv", "cli", NOW)


def testFirstExtractionStoresAndRegisters(tmp_path, monkeypatch):
    use(monkeypatch, "a")
    run(tmp_path)
    assert (tmp_path / "cgu/2026-12/x.csv").read_text() == "a"
    r = read(tmp_path / "reg.csv")[0]
    assert (r.file, r.mode, r.agency, r.base, r.referenceDate, r.note) == (
        "cgu/2026-12/x.csv", "automatico", "cgu", "x", "2026-11-30", "")
    assert r.extractedAt == NOW.isoformat() and r.sizeBytes == 1


def testSameHashInMonthBecomesNoChange(tmp_path, monkeypatch):
    use(monkeypatch, "a")
    run(tmp_path)
    run(tmp_path)
    rows = read(tmp_path / "reg.csv")
    assert len(list((tmp_path / "cgu/2026-12").iterdir())) == 1
    assert len(rows) == 2 and rows[1].note == "sem mudança"
    assert rows[1].file == rows[0].file and rows[1].sha256 == rows[0].sha256


def testDifferentHashSameNameGetsSuffix(tmp_path, monkeypatch):
    use(monkeypatch, "a")
    run(tmp_path)
    use(monkeypatch, "b")
    run(tmp_path)
    assert (tmp_path / "cgu/2026-12/x.csv").read_text() == "a"
    assert (tmp_path / "cgu/2026-12/x_20261201T040000.csv").read_text() == "b"
    r = read(tmp_path / "reg.csv")[1]
    assert r.note == "extração adicional"
    assert r.file == "cgu/2026-12/x_20261201T040000.csv"


def testSubfolderPreserved(tmp_path, monkeypatch):
    def extract(source, folder, now):
        (folder / "zip").mkdir()
        f = folder / "zip" / "z.zip"
        f.write_text("z")
        return [FetchedFile(f, "u")]

    monkeypatch.setitem(runner.EXTRACTORS, "http", extract)
    run(tmp_path)
    assert (tmp_path / "cgu/2026-12/zip/z.zip").exists()
    assert read(tmp_path / "reg.csv")[0].file == "cgu/2026-12/zip/z.zip"


def testFailureHalfwayLeavesNoTrace(tmp_path, monkeypatch):
    def extract(source, folder, now):
        (folder / "x.csv").write_text("half")
        raise OSError("down")

    monkeypatch.setitem(runner.EXTRACTORS, "http", extract)
    with pytest.raises(OSError):
        run(tmp_path)
    assert not (tmp_path / "cgu/2026-12").exists()
    assert not (tmp_path / "reg.csv").exists()
    assert not (tmp_path / ".tmp/x").exists()


def testNewNameInSameMonthIsAdditionalExtraction(tmp_path, monkeypatch):
    # CGU puts the date in the name: the repeat on 03/12 brings another name, no collision
    for name, c in [("20261202_CNEP.zip", "a"), ("20261203_CNEP.zip", "b")]:
        def extract(source, folder, now, name=name, c=c):
            f = folder / name
            f.write_text(c)
            return [FetchedFile(f, "u")]
        monkeypatch.setitem(runner.EXTRACTORS, "http", extract)
        run(tmp_path)
    rows = read(tmp_path / "reg.csv")
    assert rows[0].note == ""
    assert (rows[1].file, rows[1].note) == ("cgu/2026-12/20261203_CNEP.zip", "extração adicional")


def testSeveralFilesInFirstExtractionAreNotAdditional(tmp_path, monkeypatch):
    def extract(source, folder, now):
        for n in ("a.zip", "a.csv"):
            (folder / n).write_text(n)
        return [FetchedFile(folder / "a.zip", "u"), FetchedFile(folder / "a.csv", "u")]

    monkeypatch.setitem(runner.EXTRACTORS, "http", extract)
    run(tmp_path)
    assert [r.note for r in read(tmp_path / "reg.csv")] == ["", ""]


def testNoChangeKeepsExtractorNote(tmp_path, monkeypatch):
    def extract(source, folder, now):
        f = folder / "x.csv"
        f.write_text("a")
        return [FetchedFile(f, "u", note="via página pública")]

    monkeypatch.setitem(runner.EXTRACTORS, "http", extract)
    run(tmp_path)
    run(tmp_path)
    assert read(tmp_path / "reg.csv")[1].note == "via página pública; sem mudança"


def testThirdExtractionSameInstantDoesNotOverwrite(tmp_path, monkeypatch):
    for c in "abc":
        use(monkeypatch, c)
        run(tmp_path)
    folder = tmp_path / "cgu/2026-12"
    assert (folder / "x.csv").read_text() == "a"
    assert (folder / "x_20261201T040000.csv").read_text() == "b"
    assert (folder / "x_20261201T040000_2.csv").read_text() == "c"
