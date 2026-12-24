"""Cửa sổ hẹp: khung làm bài không bị ép về 0, cột phụ tự gập / mở lại, toolbar không mất nút."""
import json

import pytest

from quiz_judge import library
from test_app_smoke import SEED, js, pump


@pytest.fixture
def win(tmp_path, monkeypatch):
    monkeypatch.setenv("QJ_HOME", str(tmp_path / "lib"))
    monkeypatch.setenv("QUIZ_JUDGE_DATA", str(tmp_path / "data"))
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow
    app()
    raw, _w, img = library.read_source(SEED / "demo-5-dang")
    library.create("demo", raw, images_from=img)
    w = MainWindow(Settings.load())
    w.show()
    w.resize(1440, 880)
    assert pump(app(), lambda: w.view._ready)
    yield w
    w.view.attempt = None      # đang làm dở mà đóng thì app hỏi lại (hộp thoại chặn test)
    w.close()


def app():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    return QApplication.instance() or QApplication([])


def spin(ms):
    pump(app(), lambda: False, ms / 1000)


def test_side_panels_and_quiz_width(win):
    assert all(s > 0 for s in win.split.sizes())
    for width in (900, 700, 520, 420):
        win.resize(width, 640)
        spin(60)
        assert win.width() == width
        assert win.view.width() >= 380
    assert win.split.sizes()[0] == 0 and win.split.sizes()[2] == 0
    win.show_right(win.notes)
    assert win.split.sizes()[2] > 0 and win.view.width() >= 180
    win.resize(1440, 880)
    spin(60)
    assert all(s > 0 for s in win.split.sizes())


def test_side_widths_shrink_and_return(win):
    win._side_w = {0: 320, 2: 420}
    win._fit_sides()
    spin(30)
    before = win.split.sizes()
    assert (before[0], before[2]) == (320, 420)
    for width in (700, 1010, 1440):
        win.resize(width, 700)
        spin(60)
        assert win.view.width() >= 380
    assert win.split.sizes() == before                  # thu hẹp rồi mở rộng: cột về đúng độ rộng cũ
    win.close()
    assert win.settings.side_widths == [320, 420]


def test_page_has_no_horizontal_overflow(win):
    win.view.start("practice")
    for width in (900, 520, 420):
        win.resize(width, 640)
        spin(250)
        d = json.loads(js(app(), win.view, "JSON.stringify([document.documentElement.scrollWidth, innerWidth])"))
        assert d[0] <= d[1], f"tràn ngang ở {width}px: {d}"


def test_toolbar_overflow(win):
    win.resize(460, 640)
    spin(80)
    assert win.overflow.more.isVisible()
    win.overflow._fill_menu()
    texts = {a.text() for a in win.overflow.menu.actions()}
    assert {"Sáng/Tối", "Thêm", "Làm lại câu sai"} <= texts
    assert {"◧", "◨"} <= {a.text() for a in win.tb.actions() if a.isVisible()}
