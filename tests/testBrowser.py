from tcc_data import browser


def _open(tmp_path, monkeypatch):
    monkeypatch.setattr(browser.webdriver, "Chrome", lambda **kw: kw)
    return browser.openChromium(tmp_path)


def testWithoutVariablesUsesSeleniumManager(tmp_path, monkeypatch):
    for v in ("TCC_CHROME_BIN", "TCC_CHROMEDRIVER", "TCC_CHROME_NO_SANDBOX"):
        monkeypatch.delenv(v, raising=False)
    kw = _open(tmp_path, monkeypatch)
    assert kw["service"] is None
    assert kw["options"].binary_location == ""
    assert "--no-sandbox" not in kw["options"].arguments


def testContainerVariables(tmp_path, monkeypatch):
    monkeypatch.setenv("TCC_CHROME_BIN", "/usr/bin/chromium")
    monkeypatch.setenv("TCC_CHROMEDRIVER", "/usr/bin/chromedriver")
    monkeypatch.setenv("TCC_CHROME_NO_SANDBOX", "1")
    kw = _open(tmp_path, monkeypatch)
    assert kw["service"].path == "/usr/bin/chromedriver"
    assert kw["options"].binary_location == "/usr/bin/chromium"
    assert "--no-sandbox" in kw["options"].arguments
