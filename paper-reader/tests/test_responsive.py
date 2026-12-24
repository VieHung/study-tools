"""Cửa sổ hẹp: cột phụ tự gập / mở lại, toolbar không mất nút, PDF co theo khung."""
import pymupdf
import pytest
from PySide6.QtCore import QEventLoop, QTimer

from paper_reader import library
from paper_reader.config import Settings, db_path
from paper_reader.db import Database


def spin(ms: int):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


@pytest.fixture
def win(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_READER_HOME", str(tmp_path / "home"))
    from paper_reader.ui.mainwindow import MainWindow
    from paper_reader.ui.theme import apply_theme
    apply_theme(qapp, False)
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page().insert_text((72, 72), "A Demo Paper About Things", fontsize=16)
    doc.save(tmp_path / "a.pdf")
    db = Database(db_path())
    pid = library.import_local(db, str(tmp_path / "a.pdf"), lambda *_: None)
    w = MainWindow(db, Settings.load())
    w.show()
    w.resize(1500, 900)
    w.open_paper(pid)
    spin(250)
    yield w
    w.close()


def shown(w):
    return {a.text() for a in w.overflow.bar.actions() if a.isVisible()}


def test_panels_collapse_and_come_back(win):
    assert not win.left.isHidden() and not win.right.isHidden()
    win.resize(900, 640); spin(50)
    assert win.width() == 900
    assert win.left.isHidden() and not win.right.isHidden()
    win.resize(560, 640); spin(50)
    assert win.width() == 560
    assert win.left.isHidden() and win.right.isHidden()
    win.a_left.trigger(); spin(50)                       # người dùng tự mở ở cửa sổ hẹp
    assert not win.left.isHidden() and win.right.isHidden()
    win.a_right.trigger(); spin(50)                      # mở cột kia → cột này nhường chỗ
    assert win.left.isHidden() and not win.right.isHidden()
    win.resize(1500, 900); spin(50)
    assert not win.left.isHidden() and not win.right.isHidden()


def test_panel_closed_by_user_stays_closed(win):
    win.a_left.trigger()
    win.resize(560, 640); spin(30)
    win.resize(1500, 900); spin(30)
    assert win.left.isHidden() and not win.right.isHidden()


def test_dock_widths_shrink_and_return(win):
    assert (win.left.width(), win.right.width()) == (300, 400)
    win._dock_w = {0: 330, 1: 430}
    win._fit_docks(); spin(30)
    assert (win.left.width(), win.right.width()) == (330, 430)
    win.resize(560, 640); spin(50)
    win.resize(1080, 700); spin(50)
    assert win.current_view().width() >= 400
    win.resize(1500, 900); spin(50)
    assert (win.left.width(), win.right.width()) == (330, 430)      # thu hẹp rồi mở rộng: về đúng độ rộng cũ
    win.close()
    assert win.settings.side_widths == [330, 430]


def test_toolbar_overflow_keeps_every_action_reachable(win):
    wide = max(1500, win.overflow._measure() + 40)          # font Windows rộng hơn
    win.resize(wide, 900); spin(80)
    everything = shown(win)
    assert not win.overflow.more.isVisible()
    win.resize(520, 640); spin(80)
    now = shown(win)
    assert {"◧ Thư viện", "Công cụ ◨"} <= now               # nút mở cột không bao giờ bị đẩy ra ngoài
    assert win.overflow.more.isVisible()
    win.overflow._fill_menu()
    assert everything - now - {""} <= {a.text() for a in win.overflow.menu.actions()}
    assert ("+" in now) == ("−" in now)                     # hai nút phóng/thu luôn đi cùng nhau
    assert win.a_export in win.actions()                    # phím tắt vẫn thuộc cửa sổ
    win.resize(wide, 900); spin(80)
    assert shown(win) == everything
    assert not win.overflow.more.isVisible()


def test_pdf_follows_width_unless_user_zoomed(win):
    v = win.current_view()
    wide = v.zoom
    win.resize(520, 640); spin(200)
    assert v.zoom < wide
    assert v.container.width() <= v.viewport().width() + 2      # không phải cuộn ngang
    win.resize(1500, 900); spin(200)
    assert v.zoom == pytest.approx(wide, abs=0.01)
    v.zoom_in()
    z = v.zoom
    win.resize(700, 640); spin(200)
    assert v.zoom == z                                          # đã tự chỉnh thì giữ nguyên
