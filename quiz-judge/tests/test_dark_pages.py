"""Chế độ tối phải phủ kín khung, kể cả khi nội dung ngắn hơn khung (từng bị trắng nửa dưới)."""
import json
from pathlib import Path

import pytest

import quiz_judge

PAGES = sorted((Path(quiz_judge.__file__).parent / "assets").glob("*.html"))


@pytest.fixture(scope="module")
def app():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    yield QApplication.instance() or QApplication([])


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_dark_background_covers_whole_page(app, page):
    import time
    from PySide6.QtCore import QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView

    def wait(cond):
        end = time.monotonic() + 15
        while not cond() and time.monotonic() < end:
            app.processEvents()
            time.sleep(0.01)
        assert cond()
    w, loaded, got = QWebEngineView(), [], []
    w.resize(400, 700)
    w.loadFinished.connect(loaded.append)
    w.load(QUrl.fromLocalFile(str(page)))
    wait(lambda: loaded)
    w.page().runJavaScript("""setTheme(true); const c = e => getComputedStyle(e).backgroundColor;
        const dark = [c(document.documentElement), c(document.body)]; setTheme(false);
        JSON.stringify([...dark, c(document.documentElement)])""", 0, got.append)
    wait(lambda: got)
    html, body, light = json.loads(got[0])
    assert html == body != light
    import shiboken6
    shiboken6.delete(w)             # huỷ trang trước QApplication, nếu không QtWebEngine crash lúc thoát
