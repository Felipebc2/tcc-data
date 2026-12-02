from openpyxl import Workbook

from tcc_data.extratores import EXTRATORES, painel_powerbi


def xlsx(tmp_path, rodape):
    wb = Workbook()
    ws = wb.active
    ws.append(["Órgão", "Sanção"])
    for i in range(50):
        ws.append(["Ministério da Educação", f"s{i}"])
    ws.append([])
    for linha in rodape:
        ws.append([linha])
    caminho = tmp_path / "data.xlsx"
    wb.save(caminho)
    return caminho


def test_detecta_truncamento(tmp_path):
    aviso = "Exported data exceeded the allowed volume. Some data may have been omitted."
    caminho = xlsx(tmp_path, ["Applied filters:", aviso])
    assert painel_powerbi.exportacao_truncada(caminho)


def test_exportacao_completa(tmp_path):
    caminho = xlsx(tmp_path, ["Applied filters:\nDescrição Ministério is Ministério da Educação"])
    assert not painel_powerbi.exportacao_truncada(caminho)


def test_dia_referencia():
    # painel em en-US: M/D/AAAA
    assert painel_powerbi.dia_referencia("Dia de referência >> 12/1/2026Periodicidade") == "2026-12-01"
    assert painel_powerbi.dia_referencia("sem data") == ""


def test_registrado():
    assert EXTRATORES["painel_powerbi"] is painel_powerbi.extrair
