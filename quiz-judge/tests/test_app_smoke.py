"""Dựng cửa sổ chính (offscreen), làm một lượt luyện tập qua trang web thật (QWebChannel) rồi xem lại.

Đặt QJ_SHOT=<thư mục> để lưu ảnh chụp từng bước.
"""
import json
import os
import shutil
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

SEED = Path(__file__).parent.parent / "seed"
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    return QApplication.instance() or QApplication([])


def pump(app, cond, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def js(app, view, code, timeout=10):
    box = {}
    view.web.page().runJavaScript(code, 0, lambda r: box.setdefault("r", r))
    assert pump(app, lambda: "r" in box, timeout), f"JS không trả lời: {code}"
    return box["r"]


def shot(app, w, name):
    d = os.environ.get("QJ_SHOT")
    if d:
        pump(app, lambda: False, timeout=1.2)
        Path(d).mkdir(parents=True, exist_ok=True)
        w.grab().save(str(Path(d) / f"{name}.png"))


def test_practice_flow(qapp, tmp_lib):
    from quiz_judge import library
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow
    for d in SEED.iterdir():
        shutil.copytree(d, tmp_lib / d.name)
    w = MainWindow(Settings())
    w.resize(1500, 920)
    w.show()
    w.library.reload()
    w.open_quiz("demo-5-dang")
    v = w.view
    assert pump(qapp, lambda: v.ready), "trang quiz.html không nạp được QWebChannel"
    assert pump(qapp, lambda: js(qapp, v, "document.querySelector('h1') && document.querySelector('h1').textContent")
                == "Tổng hợp — đủ 5 dạng câu hỏi (demo)")
    shot(qapp, w, "1-tong-quan")

    # bắt đầu luyện tập qua nút trong trang
    js(qapp, v, "document.querySelector('button.primary').click(); 1")
    assert pump(qapp, lambda: v.attempt is not None and js(qapp, v, "!!document.getElementById('q_stable')"))
    a = v.attempt
    assert a["mode"] == "practice" and "correct" not in json.dumps(js(qapp, v, "JSON.stringify(S.questions)"))

    # câu nhiều đáp án: chọn C, D (chỉ số gốc 2, 3) rồi Kiểm tra
    js(qapp, v, "document.querySelectorAll('input[name=q_stable]').forEach(e => { if (['2','3'].includes(e.value)) "
                "{ e.checked = true; e.dispatchEvent(new Event('change')); } }); 1")
    js(qapp, v, "checkOne('stable'); 1")
    assert pump(qapp, lambda: "stable" in a["checked"])
    assert a["checked"]["stable"]["grade"]["status"] == "correct"
    # điền số kiểu Việt + đơn vị
    js(qapp, v, "const i = document.getElementById('in_shannon'); i.value = '66,58 Mbps'; "
                "i.dispatchEvent(new Event('input')); checkOne('shannon'); 1")
    assert pump(qapp, lambda: "shannon" in a["checked"])
    assert a["checked"]["shannon"]["grade"]["status"] == "correct"
    # ghép cặp: đúng 3/4
    js(qapp, v, """(() => { const want = {'0': 'Thuộc tính công khai', '1': 'Thuộc tính được bảo vệ',
        '2': 'Thuộc tính riêng tư', '3': 'Thuộc tính tĩnh (static)'};
        for (const [k, t] of Object.entries(want)) { const s = document.getElementById('m_uml_' + k); s.value = t;
        s.dispatchEvent(new Event('change')); } checkOne('uml'); return 1; })()""")
    assert pump(qapp, lambda: "uml" in a["checked"])
    assert a["checked"]["uml"]["grade"]["status"] == "partial"
    shot(qapp, w, "2-luyen-tap")

    # điền ngắn chưa kiểm tra, rồi Kết thúc → nộp
    js(qapp, v, "const s = document.getElementById('in_subnet'); s.value = '10.20.30.192'; "
                "s.dispatchEvent(new Event('input')); submitAll(false); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    e = library.get("demo-5-dang")
    saved = e.attempts()
    assert len(saved) == 1
    res = saved[0]["result"]
    assert res["items"]["subnet"]["status"] == "correct"
    assert res["items"]["inv"]["status"] == "blank"
    assert res["score"] == 2 + 2 + 1.5 + 1
    assert pump(qapp, lambda: js(qapp, v, "document.querySelectorAll('.card.q').length") == 7)
    assert w.history.table.rowCount() == 1
    shot(qapp, w, "3-xem-lai")

    # xác nhận đáp án câu tcp từ trang xem lại
    js(qapp, v, "qj.confirm('tcp', true); 1")
    assert pump(qapp, lambda: library.get("demo-5-dang").key_summary()["user"] == 1)
    assert pump(qapp, lambda: js(qapp, v, "RV.items.find(x => x.id === 'tcp').key_source") == "user")

    # Làm lại câu sai từ lượt vừa nộp
    js(qapp, v, f"qj.start('retry_from:{saved[0]['id']}'); 1")
    assert pump(qapp, lambda: v.attempt is not None)
    assert set(v.attempt["qids"]) == {"uml", "inv", "tcp", "osi"}

    # sửa quiz.toml khi đang làm bài: không phá lượt đang làm
    p = e.path
    p.write_text(p.read_text(encoding="utf-8").replace('title = "Tổng hợp', 'title = "Tổng hợp (sửa)'), encoding="utf-8")
    assert pump(qapp, lambda: w.entry.title.startswith("Tổng hợp (sửa)"))
    assert v.attempt is not None and v.attempt_entry.title.startswith("Tổng hợp — ")
    # Thoát khi đã trả lời → hỏi lại trong trang, chưa bỏ lượt
    js(qapp, v, "document.querySelector('input[name=q_tcp][value=\"0\"]').click(); leave(); 1")
    assert pump(qapp, lambda: js(qapp, v, "!!document.getElementById('cfm')"))
    assert v.attempt is not None
    # file đề hỏng giữa chừng: vẫn nộp được, chấm theo bản chụp lúc bắt đầu
    good = p.read_text(encoding="utf-8")
    p.write_text(good.replace('type = "matching"', 'type = "matchin"', 1), encoding="utf-8")
    assert pump(qapp, lambda: w.entry.quiz is None)
    js(qapp, v, "submitAll(false); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    assert len(library.get("demo-5-dang").attempts()) == 2
    assert v.review_attempt["result"]["items"]["tcp"]["status"] == "correct"

    # đề lỗi vẫn mở được, hiện lỗi
    w.open_quiz("demo-5-dang")
    assert pump(qapp, lambda: js(qapp, v, "!!document.querySelector('.errors')"))
    p.write_text(good, encoding="utf-8")
    assert pump(qapp, lambda: w.entry.quiz is not None)
    assert pump(qapp, lambda: js(qapp, v, "document.querySelector('h1') && document.querySelector('h1').textContent")
                .startswith("Tổng hợp (sửa)"))
    w.chat.ctx_last.setChecked(True)
    w.close()


def test_exam_mode_dark(qapp, tmp_lib):
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow
    shutil.copytree(FIXTURES / "de-thi-thu", tmp_lib / "de-thi-thu")
    w = MainWindow(Settings())
    w.resize(1500, 920)
    w.show()
    w.set_dark(True)
    w.open_quiz("de-thi-thu")
    assert w.library.current_slug() == "de-thi-thu"
    v = w.view
    assert pump(qapp, lambda: v.ready)
    w._start("exam")
    assert pump(qapp, lambda: v.attempt is not None and js(qapp, v, "!!document.getElementById('q_c7')"))
    assert v.attempt["time_limit_sec"] == 12 * 60
    js(qapp, v, "const i = document.getElementById('in_c7'); i.value = '80'; i.dispatchEvent(new Event('input')); "
                "document.querySelector('input[name=q_c3][value=\"0\"]').click(); 1")
    assert pump(qapp, lambda: js(qapp, v, "document.getElementById('timer').textContent").startswith("⏱"))
    shot(qapp, w, "4-thi-thu-toi")
    # nộp khi còn câu trống → hỏi xác nhận trong trang, bấm lần 2 mới nộp
    js(qapp, v, "submitAll(false); 1")
    assert pump(qapp, lambda: js(qapp, v, "!!document.getElementById('cfm')"))
    assert v.attempt is not None
    js(qapp, v, "submitAll(false); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    items = v.review_attempt["result"]["items"]
    assert items["c7"]["status"] == "correct" and items["c3"]["status"] == "correct"
    assert v.review_attempt["result"]["score"] == 2
    shot(qapp, w, "5-xem-lai-toi")
    w.close()


def test_notes_tab_and_srs(qapp, tmp_lib, monkeypatch):
    from quiz_judge import library
    from quiz_judge.config import Settings
    from quiz_judge.ui import mainwindow
    from quiz_judge.ui.mainwindow import MainWindow
    shutil.copytree(SEED / "demo-5-dang", tmp_lib / "demo-5-dang")

    class FakeDialog:                        # thay hộp thoại ghi chú (không exec được khi offscreen)
        def __init__(self, title, q, key, note, parent=None):
            self.note = note

        def exec(self):
            return True

        def text(self):
            return "Nhớ: **/27** → mặt nạ 255.255.255.224"
    monkeypatch.setattr(mainwindow, "NoteDialog", FakeDialog)
    w = MainWindow(Settings())
    w.resize(1500, 920)
    w.show()
    w.open_quiz("demo-5-dang")
    v = w.view
    assert pump(qapp, lambda: v.ready)
    w.right.setCurrentWidget(w.notes)
    # ghi chú chung tự lưu vào notes.md
    w.notes.editor.setPlainText("## Kiến thức trọng tâm\n- Shannon: $C = B\\log_2(1+SNR)$")
    assert pump(qapp, lambda: (tmp_lib / "demo-5-dang" / "notes.md").exists(), timeout=5)
    # luyện tập 1 câu → 📝 ghi chú + 📌 ôn lại từ trang
    w._start("practice")
    assert pump(qapp, lambda: v.attempt is not None and js(qapp, v, "!!document.getElementById('q_subnet')"))
    js(qapp, v, "const s = document.getElementById('in_subnet'); s.value = '10.20.30.223'; "
                "s.dispatchEvent(new Event('input')); checkOne('subnet'); 1")
    assert pump(qapp, lambda: "subnet" in v.attempt["checked"])
    js(qapp, v, "qj.note('subnet'); 1")
    assert pump(qapp, lambda: library.get("demo-5-dang").qnotes().get("subnet"))
    assert pump(qapp, lambda: js(qapp, v, "!!document.querySelector('#q_subnet .note')"))
    assert w.notes.list.count() == 1 and "255.255.255.224" in w.notes.list.item(0).text()
    js(qapp, v, "qj.pin('tcp', true); 1")
    assert pump(qapp, lambda: library.get("demo-5-dang").due() == ["tcp"])
    js(qapp, v, "submitAll(false); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    e = library.get("demo-5-dang")
    assert e.srs()["subnet"]["box"] == 1 and "stable" in e.srs()      # mọi câu của lượt vào lịch ôn
    assert e.due() == []                                           # tcp đã ôn (bỏ trống → hộp 1, mai ôn)
    shot(qapp, w, "6-ghi-chu")
    # bấm ghi chú trong danh sách → nhảy tới câu ở trang xem lại
    w.notes.list.itemClicked.emit(w.notes.list.item(0))
    assert pump(qapp, lambda: js(qapp, v, "!!document.querySelector('#q_subnet.focus')"), timeout=5)
    # ôn tập: ghim lại một câu rồi F8
    e.pin("osi")
    w._start("srs")
    assert pump(qapp, lambda: v.attempt is not None and v.attempt["qids"] == ["osi"])
    assert js(qapp, v, "document.querySelector('.badge').textContent") == "Ôn tập"
    js(qapp, v, "leave(); 1")
    # notes.md đổi bên ngoài (Claude viết thêm) → tab nạp lại
    p = tmp_lib / "demo-5-dang" / "notes.md"
    p.write_text(p.read_text(encoding="utf-8") + "\n\n## Tờ ôn tập — Claude\n- ý A", encoding="utf-8")
    assert pump(qapp, lambda: "Tờ ôn tập" in w.notes.editor.toPlainText(), timeout=5)
    w.close()


def test_toggle_side_panels(qapp, tmp_lib):
    """Ctrl+B gập/mở cột Thư viện, Ctrl+D gập/mở cột phải; mở lại về độ rộng cũ, kể cả khi bị gập từ trước."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow

    w = MainWindow(Settings())
    w.resize(1500, 920)
    w.show()
    assert pump(qapp, lambda: w.split.sizes()[0] == 300 and w.split.sizes()[2] == 400, 5)    # độ rộng mặc định
    left, _, right = w.split.sizes()

    w.activateWindow()
    QTest.keyClick(w, Qt.Key_B, Qt.ControlModifier)
    qapp.processEvents()
    assert w.split.sizes()[0] == 0
    QTest.keyClick(w, Qt.Key_B, Qt.ControlModifier)
    qapp.processEvents()
    assert w.split.sizes()[0] == left

    QTest.keyClick(w, Qt.Key_D, Qt.ControlModifier)
    qapp.processEvents()
    assert w.split.sizes()[2] == 0
    QTest.keyClick(w, Qt.Key_D, Qt.ControlModifier)
    qapp.processEvents()
    assert w.split.sizes()[2] == right

    # cột bị gập sẵn (kéo tay / trạng thái lưu từ lần trước) → mở lại với độ rộng mặc định
    s = w.split.sizes()
    w.split.setSizes([0, s[0] + s[1], s[2]])
    w.toggle_side(0)
    assert w.split.sizes()[0] >= 160
    w.close()


def test_pinned_subpage(qapp, tmp_lib):
    """📌 Ghim ở trang xem lại → trang con Câu đã ghim (F9) → ghim còn sau khi nộp bài → luyện riêng câu đã ghim."""
    from quiz_judge import library
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow
    shutil.copytree(SEED / "demo-5-dang", tmp_lib / "demo-5-dang")
    w = MainWindow(Settings())
    w.resize(1500, 920)
    w.show()
    w.open_quiz("demo-5-dang")
    v = w.view
    assert pump(qapp, lambda: v.ready)
    assert pump(qapp, lambda: "Câu đã ghim (0)" in js(qapp, v, "document.body.innerText"))
    w._start("practice")
    assert pump(qapp, lambda: v.attempt is not None)
    js(qapp, v, "submitAll(true); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    js(qapp, v, "qj.pin('tcp', true); qj.pin('uml', true); 1")
    assert pump(qapp, lambda: library.get("demo-5-dang").pinned() == ["tcp", "uml"]
                or library.get("demo-5-dang").pinned() == ["uml", "tcp"])
    assert pump(qapp, lambda: js(qapp, v, "RV.items.find(x => x.id === 'tcp').pinned") is True)
    assert "📌 Bỏ ghim" in js(qapp, v, "document.getElementById('q_tcp').innerText")

    w.show_pinned()
    assert pump(qapp, lambda: js(qapp, v, "document.querySelectorAll('.card.q.pin').length") == 2)
    assert v.page == "pinned"
    shot(qapp, w, "6-cau-da-ghim")
    # luyện riêng câu đã ghim, nộp: ghim vẫn còn
    js(qapp, v, "document.querySelector('.bar button.primary').click(); 1")
    assert pump(qapp, lambda: v.attempt is not None)
    assert v.attempt["mode"] == "pinned" and set(v.attempt["qids"]) == {"tcp", "uml"}
    js(qapp, v, "submitAll(true); 1")
    assert pump(qapp, lambda: v.review_attempt is not None)
    assert len(library.get("demo-5-dang").pinned()) == 2
    # quay lại trang con, bỏ ghim một câu ngay trên trang → trang vẽ lại
    w.show_pinned()
    assert pump(qapp, lambda: js(qapp, v, "document.querySelectorAll('.card.q.pin').length") == 2)
    js(qapp, v, "qj.pin('tcp', false); 1")
    assert pump(qapp, lambda: js(qapp, v, "document.querySelectorAll('.card.q.pin').length") == 1)
    assert library.get("demo-5-dang").pinned() == ["uml"]
    js(qapp, v, "qj.leave(); 1")
    assert pump(qapp, lambda: "Câu đã ghim (1)" in js(qapp, v, "document.body.innerText"))
    shot(qapp, w, "7-tong-quan-ghim")
    w.close()
