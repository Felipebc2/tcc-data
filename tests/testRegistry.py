from tcc_data.registry import (
    COLUMNS,
    Extraction,
    append,
    hashInMonth,
    read,
    sha256File,
)


def _ex(file, sha):
    return Extraction(
        extractedAt="2026-12-01T03:00:05-03:00", base="b", agency="o",
        url="http://x/" + file, file=file, sizeBytes=3, sha256=sha,
        referenceDate="", mode="automatico", run="e1", note="",
    )


EX1, EX2 = _ex("a.csv", "aa"), _ex("b.csv", "bb")


def testKnownSha256(tmp_path):
    f = tmp_path / "a.txt"
    f.write_bytes(b"abc")
    assert sha256File(f) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def testAppendCreatesHeaderAndKeepsRows(tmp_path):
    reg = tmp_path / "extracoes.csv"
    append(reg, EX1)
    append(reg, EX2)
    assert reg.read_text().splitlines()[0] == ",".join(COLUMNS)
    assert read(reg) == [EX1, EX2]


def testHeaderStaysInPortuguese():
    assert COLUMNS == ("extraido_em", "base", "orgao", "url", "arquivo", "tamanho_bytes",
                       "sha256", "data_referencia", "modo", "execucao", "observacao")


def testReadMissing(tmp_path):
    assert read(tmp_path / "nothing.csv") == []


def testHashInMonth():
    assert hashInMonth([EX1], EX1.base, EX1.extractedAt[:7], EX1.sha256) == EX1
    assert hashInMonth([EX1], EX1.base, "2027-01", EX1.sha256) is None


def testCommittedRegistryIsValid():
    import csv
    import re
    from pathlib import Path, PurePosixPath

    reg = Path(__file__).resolve().parents[1] / "registro" / "extracoes.csv"
    with open(reg, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        assert tuple(next(reader)) == COLUMNS
        rows = [dict(zip(COLUMNS, r, strict=True)) for r in reader]
    assert rows
    for n, r in enumerate(rows, start=2):
        assert r["modo"] in {"automatico", "manual"}, n
        if r["modo"] == "manual":
            assert r["execucao"] == "registro retroativo", n
        assert re.fullmatch(r"[0-9a-f]{64}", r["sha256"]), n
        assert re.fullmatch(r"\d+", r["tamanho_bytes"]), n
        assert re.fullmatch(r"(\d{4}-\d{2}-\d{2})?", r["data_referencia"]), n
        a = r["arquivo"]
        assert a and "\\" not in a and not PurePosixPath(a).is_absolute(), n
        assert ".." not in PurePosixPath(a).parts, n
    assert read(reg)[0].file == rows[0]["arquivo"]  # English fields map the Portuguese columns


def testConcurrentAppendersWriteTwoCompleteRows(tmp_path):
    """The three DAGs may append at the same time: the lock serializes them (header written once)."""
    import threading
    import time

    from tcc_data.registry import registryLock

    reg = tmp_path / "extracoes.csv"
    rows = [_ex(f"{c * 5000}.csv", c * 64) for c in "ab"]  # long rows: a torn write would show
    with registryLock(reg):  # another process holding the lock (e.g. the vault step)
        threads = [threading.Thread(target=append, args=(reg, r)) for r in rows]
        for t in threads:
            t.start()
        time.sleep(0.2)
        assert not reg.exists()  # both appenders wait for the lock
    for t in threads:
        t.join(timeout=5)
    assert reg.read_text().count(",".join(COLUMNS)) == 1
    assert sorted(read(reg), key=lambda r: r.file) == rows
    assert (tmp_path / ".lock").exists()
