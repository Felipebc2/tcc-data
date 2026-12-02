import shutil
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from tcc_data.extractors import EXTRACTORS, ExtractionFailed, powerBiPanel


def xlsx(tmp_path, footer):
    wb = Workbook()
    ws = wb.active
    ws.append(["Órgão", "Sanção"])
    for i in range(50):
        ws.append(["Ministério da Educação", f"s{i}"])
    ws.append([])
    for line in footer:
        ws.append([line])
    path = tmp_path / "data.xlsx"
    wb.save(path)
    return path


def testDetectsTruncation(tmp_path):
    warning = "Exported data exceeded the allowed volume. Some data may have been omitted."
    path = xlsx(tmp_path, ["Applied filters:", warning])
    assert powerBiPanel.truncatedExport(path)


def testCompleteExport(tmp_path):
    path = xlsx(tmp_path, ["Applied filters:\nDescrição Ministério is Ministério da Educação"])
    assert not powerBiPanel.truncatedExport(path)


def testReferenceDay():
    # panel in en-US: M/D/YYYY
    assert powerBiPanel.referenceDay("Dia de referência >> 12/1/2026Periodicidade") == "2026-12-01"
    assert powerBiPanel.referenceDay("sem data") == ""


def testRegistered():
    assert EXTRACTORS["powerBiPanel"] is powerBiPanel.extract


# Real Power BI export (Painel Correição, 02/12/2026) cut to 50 rows: sheet, header, blank row and
# footer exactly as exported; ID, name and CNPJ/CPF columns anonymized.
REAL = Path(__file__).parent / "fixtures" / "powerBiExport.xlsx"
MEC = "Ministério da Educação"


def realCopy(tmp_path, footerText=None):
    path = tmp_path / "export.xlsx"
    shutil.copy(REAL, path)
    if footerText is not None:
        wb = load_workbook(path)
        ws = wb.worksheets[0]
        ws.cell(ws.max_row, 1).value = footerText
        wb.save(path)
    return path


def testRealExportHasTheFilterAndIsComplete():
    assert powerBiPanel.checkExport(REAL, MEC, "x") == ""
    assert not powerBiPanel.truncatedExport(REAL)


def testRealExportLayout():
    ws = load_workbook(REAL, read_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][0] == "ID Sanção" and len(rows[0]) == 24
    assert all(c is None for c in rows[-2])  # blank row before the footer
    assert rows[-1][0].startswith("Applied filters:")


def testRealExportWithoutTheFilterIsRefused(tmp_path):
    path = realCopy(tmp_path, "Applied filters:\nEsfera is Federal\nPoder is Executivo")
    with pytest.raises(ExtractionFailed, match="not in the footer"):
        powerBiPanel.checkExport(path, MEC, "x")


def testRealExportTruncatedIsFlagged(tmp_path):
    warning = "Exported data exceeded the allowed volume. Some data may have been omitted."
    original = powerBiPanel.footer(REAL).splitlines()[-1]
    path = realCopy(tmp_path, f"Applied filters:\nDescrição Ministério is {MEC}\n{warning}")
    assert original  # the real footer was read
    assert powerBiPanel.checkExport(path, MEC, "x") == "truncado"
