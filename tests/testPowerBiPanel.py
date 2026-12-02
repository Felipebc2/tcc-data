from openpyxl import Workbook

from tcc_data.extractors import EXTRACTORS, powerBiPanel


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
