from tcc_data import navegador


def _abrir(tmp_path, monkeypatch):
    monkeypatch.setattr(navegador.webdriver, "Chrome", lambda **kw: kw)
    return navegador.abrir_chromium(tmp_path)


def test_sem_variaveis_usa_selenium_manager(tmp_path, monkeypatch):
    for v in ("TCC_CHROME_BIN", "TCC_CHROMEDRIVER", "TCC_CHROME_NO_SANDBOX"):
        monkeypatch.delenv(v, raising=False)
    kw = _abrir(tmp_path, monkeypatch)
    assert kw["service"] is None
    assert kw["options"].binary_location == ""
    assert "--no-sandbox" not in kw["options"].arguments


def test_variaveis_do_container(tmp_path, monkeypatch):
    monkeypatch.setenv("TCC_CHROME_BIN", "/usr/bin/chromium")
    monkeypatch.setenv("TCC_CHROMEDRIVER", "/usr/bin/chromedriver")
    monkeypatch.setenv("TCC_CHROME_NO_SANDBOX", "1")
    kw = _abrir(tmp_path, monkeypatch)
    assert kw["service"].path == "/usr/bin/chromedriver"
    assert kw["options"].binary_location == "/usr/bin/chromium"
    assert "--no-sandbox" in kw["options"].arguments
