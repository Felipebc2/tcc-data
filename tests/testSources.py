from pathlib import Path

import pytest

from tcc_data import __main__ as cli
from tcc_data import runner
from tcc_data.extractors import FetchedFile
from tcc_data.registry import read
from tcc_data.sources import loadSources

ROOT = Path(__file__).parent.parent


def writeYaml(tmp_path, text):
    p = tmp_path / "f.yaml"
    p.write_text(text)
    return p


def testLoadsSixBases():
    ss = loadSources(ROOT / "sources.yaml")
    assert [s.id for s in ss] == [
        "ceis", "cnep", "ceaf", "cepim", "pnae_repasses", "sancoes_sem_procedimento_mec"]
    assert all(s.active and s.vault for s in ss)
    assert ss[0].params["probeDays"] == 15 and "{date}" in ss[0].params["url"]


def testInvalidTypeFails(tmp_path):
    p = writeYaml(tmp_path, "sources:\n- {id: zzz, agency: o, type: bad, active: true, vault: true, params: {}}\n")
    with pytest.raises(ValueError, match="zzz"):
        loadSources(p)


def testDuplicateIdFails(tmp_path):
    s = "- {id: a, agency: o, type: directFile, active: true, vault: true, params: {}}\n"
    with pytest.raises(ValueError, match="a"):
        loadSources(writeYaml(tmp_path, "sources:\n" + s + s))


def testMissingKeyFails(tmp_path):
    with pytest.raises(ValueError, match="a"):
        loadSources(writeYaml(tmp_path, "sources:\n- {id: a, agency: o}\n"))


def prepare(tmp_path, monkeypatch, failing=None):
    y = ""
    for i in ("a", "b"):
        y += f"- {{id: {i}, agency: o, type: fake, active: true, vault: true, params: {{}}}}\n"
    monkeypatch.setenv("TCC_SOURCES", str(writeYaml(tmp_path, "sources:\n" + y)))
    monkeypatch.setenv("TCC_DATA_DIR", str(tmp_path / "dados"))
    monkeypatch.setattr("tcc_data.sources.TYPES", {"directFile", "fake"})

    def extract(source, folder, now):
        if source.id == failing:
            raise RuntimeError("broke")
        f = folder / f"{source.id}.csv"
        f.write_text(source.id)
        return [FetchedFile(f, "http://u", "2026-11-30")]

    monkeypatch.setitem(runner.EXTRACTORS, "fake", extract)
    return tmp_path / "reg.csv"


def testCliSingleBase(tmp_path, monkeypatch):
    reg = prepare(tmp_path, monkeypatch)
    assert cli.main(["extract", "--base", "a", "--registry", str(reg)]) == 0
    assert [r.base for r in read(reg)] == ["a"]


def testCliUnknownBase(tmp_path, monkeypatch):
    reg = prepare(tmp_path, monkeypatch)
    with pytest.raises(SystemExit) as e:
        cli.main(["extract", "--base", "zz", "--registry", str(reg)])
    assert e.value.code == 2


def testCliOneFailsOthersContinue(tmp_path, monkeypatch, capsys):
    reg = prepare(tmp_path, monkeypatch, failing="a")
    assert cli.main(["extract", "--all", "--registry", str(reg)]) == 1
    assert [r.base for r in read(reg)] == ["b"]
    assert "a: broke" in capsys.readouterr().err


def testCliTypeWithoutExtractorClearMessage(tmp_path, monkeypatch, capsys):
    reg = prepare(tmp_path, monkeypatch)
    monkeypatch.delitem(runner.EXTRACTORS, "fake")
    assert cli.main(["extract", "--base", "a", "--registry", str(reg)]) == 1
    assert "a: no extractor registered for type 'fake'" in capsys.readouterr().err
