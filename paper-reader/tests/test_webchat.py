"""Chat web: dán câu hỏi vào ô nhập của trang (trang giả, không cần mạng), chọn nhà cung cấp, URL mở ngoài."""
import json

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtGui import QGuiApplication

from paper_reader.config import Settings
from paper_reader.ui import webchat as wc


def wait(cond, ms=9000):
    left = ms
    while left > 0 and not cond():
        loop = QEventLoop()
        QTimer.singleShot(50, loop.quit)
        loop.exec()
        left -= 50
    return cond()


@pytest.fixture
def app(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv("PAPER_READER_HOME", str(tmp_path / "home"))
    return qapp


@pytest.fixture
def chat(app):
    w = wc.WebChat()
    w.resize(420, 500)
    w.show()
    yield w
    w.shutdown()


def fake(tmp_path, body, name="page.html"):
    f = tmp_path / name
    f.write_text(f"<!doctype html><meta charset=utf-8><body>{body}</body>", encoding="utf-8")
    return wc.Provider("fake", "Trang thử", QUrl.fromLocalFile(str(f)).toString())


def text_of(chat):
    box = []
    chat.web.page().runJavaScript("document.querySelector('[contenteditable=true]').innerText", 0, box.append)
    assert wait(lambda: box, 3000)
    return box[0]


def test_insert_waits_for_late_composer_and_does_not_send(chat, tmp_path):
    p = fake(tmp_path, """<textarea style="display:none">bẫy</textarea><script>
      window.sent = 0;
      setTimeout(() => { const d = document.createElement('div'); d.contentEditable = 'true'; d.style.minHeight = '40px';
        d.addEventListener('keydown', e => { if (e.key === 'Enter') window.sent++; }); document.body.append(d); }, 900);
    </script>""")
    seen = []
    chat.status.connect(seen.append)
    chat.show_provider(p)
    chat.insert("Giải thích $x^2$\nđoạn “này”")
    assert wait(lambda: any("Đã chèn" in s for s in seen)), seen
    assert wait(lambda: "đoạn “này”" in text_of(chat), 3000)
    assert "Giải thích $x^2$" in text_of(chat)
    sent = []
    chat.web.page().runJavaScript("window.sent", 0, sent.append)
    assert wait(lambda: sent, 3000) and sent[0] == 0


def test_composer_rebuilt_after_load_still_gets_question(chat, tmp_path):
    """ChatGPT dựng lại ô nhập ngay sau khi tải: chữ dán quá sớm bị mất → phải dán vào ô mới."""
    p = fake(tmp_path, """<div id=c contenteditable=true style="min-height:40px"></div><script>
      setTimeout(() => { const n = c.cloneNode(false); c.replaceWith(n); }, 700);
      setTimeout(() => { document.querySelector('#c').innerText = ''; window.wiped = true; }, 1900);
    </script>""")
    seen = []
    chat.status.connect(seen.append)
    chat.show_provider(p)
    chat.insert("câu hỏi quan trọng")
    assert wait(lambda: any("Đã chèn" in s for s in seen)), seen
    assert text_of(chat).strip() == "câu hỏi quan trọng"


TEXTAREA = "document.querySelector('textarea').value"


def js(chat, code):
    box = []
    chat.web.page().runJavaScript(code, 0, box.append)
    assert wait(lambda: box, 3000)
    return box[0]


def inserted(chat, prompt, seen):
    n = sum("Đã chèn" in s for s in seen)
    chat.insert(prompt)
    assert wait(lambda: sum("Đã chèn" in s for s in seen) > n), seen


@pytest.mark.parametrize("body,get", [
    ("<textarea></textarea>", TEXTAREA),
    ("<div contenteditable=true style='min-height:40px'></div>", "document.querySelector('div').innerText")])
def test_unsent_question_is_replaced_but_user_draft_is_kept(chat, tmp_path, body, get):
    seen = []
    chat.status.connect(seen.append)
    chat.show_provider(fake(tmp_path, body))
    inserted(chat, "câu một\ndòng hai", seen)
    inserted(chat, "câu hai", seen)                       # câu một chưa gửi → bị thay, không nối đuôi
    assert js(chat, get).strip() == "câu hai"
    js(chat, get + " = 'tự gõ'")
    inserted(chat, "câu ba", seen)
    assert js(chat, get).split() == "tự gõ câu ba".split()


def test_waits_while_dialog_blocks_composer(chat, tmp_path):
    """Hộp thoại cookie giữ focus: app báo và đợi, không tự bấm; đóng xong thì chèn."""
    seen = []
    chat.status.connect(seen.append)
    chat.show_provider(fake(tmp_path, """<textarea></textarea><dialog><button onclick="window.clicked=1">Accept</button></dialog>
      <script>document.querySelector('dialog').showModal()</script>"""))
    chat.insert("câu hỏi")
    assert wait(lambda: any("hộp thoại" in s for s in seen)), seen
    assert js(chat, TEXTAREA) == "" and not js(chat, "window.clicked || 0")
    js(chat, "document.querySelector('dialog').close()")
    assert wait(lambda: any("Đã chèn" in s for s in seen)), seen
    assert js(chat, TEXTAREA) == "câu hỏi"


def test_no_composer_leaves_question_in_clipboard(chat, tmp_path, monkeypatch):
    chat._insert_timer.setInterval(10)
    seen = []
    chat.status.connect(seen.append)
    chat.show_provider(fake(tmp_path, "<h1>Đăng nhập</h1><input type=email>"))
    chat.insert("câu hỏi")
    assert wait(lambda: any("Ctrl+V" in s for s in seen)), seen
    assert QGuiApplication.clipboard().text() == "câu hỏi"


def test_release_and_reopen_keeps_provider(chat, tmp_path):
    p = fake(tmp_path, "<div contenteditable=true>x</div>")
    chat.show_provider(p)
    chat.release()
    assert chat.web is None
    chat.hide()
    chat.show()
    assert chat.web is not None and chat.provider is p


def test_ask_url_and_hosts():
    claude, gemini = wc.PROVIDERS["claude"], wc.PROVIDERS["gemini"]
    assert wc.ask_url(claude, "a b&c=ế?") == "https://claude.ai/new?q=a%20b%26c%3D%E1%BA%BF%3F"
    assert wc.ask_url(claude, "ế" * 400) is None          # quá dài cho URL → dán bằng clipboard
    assert wc.ask_url(gemini, "xin chào") is None
    assert wc.ask_url(wc.PROVIDERS["chatgpt"], "a") == "https://chatgpt.com/?prompt=a"      # ?q= sẽ tự gửi
    assert wc.is_internal("claude.ai") and wc.is_internal("auth.openai.com") and wc.is_internal("accounts.google.com")
    assert not wc.is_internal("notclaude.ai") and not wc.is_internal("claude.ai.evil.com")
    assert not wc.is_internal("arxiv.org") and not wc.is_internal("www.google.com")


def test_open_in_browser_is_one_way_and_says_so(app, monkeypatch):
    opened = []
    monkeypatch.setattr(wc.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    gpt, gemini = wc.PROVIDERS["chatgpt"], wc.PROVIDERS["gemini"]
    assert "không chuyển về app" in wc.open_in_browser(gpt, "") and opened[-1] == "https://chatgpt.com/"
    assert "kèm câu hỏi" in wc.open_in_browser(gpt, "vì sao?") and "prompt=" in opened[-1]
    assert "Ctrl+V" in wc.open_in_browser(gemini, "vì sao?")
    assert QGuiApplication.clipboard().text() == "vì sao?"


def test_login_page_shows_passkey_hint_then_clears(chat):
    seen = []
    chat.status.connect(seen.append)
    chat.provider = wc.PROVIDERS["claude"]
    for u in ("https://claude.ai/new", "https://claude.ai/login?returnTo=/new", "https://accounts.google.com/signin",
              "https://claude.ai/new"):
        chat._url_changed(QUrl(u))
    assert len(seen) == 2 and "Passkey" in seen[0] and seen[1] == ""
    assert chat._last_url["claude"].path() == "/new"        # không bao giờ quay lại trang đăng nhập
    assert not wc.is_login(QUrl("https://gemini.google.com/app"))


@pytest.mark.parametrize("size", [9, 14, 20])
def test_provider_names_are_never_cut(app, size):
    from PySide6.QtWidgets import QStyle, QStyleOptionComboBox
    box = wc.ProviderBox(Settings())
    f = box.font()
    f.setPointSize(size)
    box.setFont(f)
    box.resize(box.sizeHint())
    opt = QStyleOptionComboBox()
    box.initStyleOption(opt)
    room = box.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, opt, QStyle.SubControl.SC_ComboBoxEditField, box)
    assert room.width() >= max(box.fontMetrics().horizontalAdvance(box.itemText(i)) for i in range(box.count()))


def test_default_provider(monkeypatch):
    s = Settings()
    monkeypatch.setattr(wc.shutil, "which", lambda c: None)
    assert wc.default_provider(s) == "claude"             # máy không có CLI → chat web
    monkeypatch.setattr(wc.shutil, "which", lambda c: "/x/claude")
    assert wc.default_provider(s) == wc.CLI
    s.ai_provider = "gemini"
    assert wc.default_provider(s) == "gemini"


def test_switching_to_cli_cancels_pending_insert(app, tmp_path, monkeypatch):
    from paper_reader.config import db_path
    from paper_reader.db import Database
    from paper_reader.ui.chat import AskPanel
    monkeypatch.setitem(wc.PROVIDERS, "fake", fake(tmp_path, "<h1>Đăng nhập</h1>"))
    s = Settings()
    s.ai_provider, s.claude_cmd = "fake", "khong-co-lenh-nay"    # không bao giờ gọi claude thật từ test
    panel = AskPanel(Database(db_path()), s)
    panel.webchat._insert_timer.setInterval(10)
    panel.show()
    panel.input.setPlainText("hello")
    seen = []
    panel.webchat.status.connect(seen.append)
    panel._send_or_stop()
    assert panel.web_mode and any("Đang chèn" in t for t in seen)
    panel.provider_box.select(wc.CLI)
    wait(lambda: False, 1500)
    assert panel.status.text() == ""                       # không báo “Chưa chèn được…” khi đã sang Claude Code
    panel.webchat.status.emit("muộn")
    assert panel.status.text() == ""
    panel.webchat.shutdown()
    import shiboken6
    shiboken6.delete(panel)         # khung Claude Code cũng là một trang web: huỷ trước QApplication


def test_panel_switches_and_builds_context(app, monkeypatch):
    from paper_reader.config import db_path
    from paper_reader.db import Database
    from paper_reader.ui.chat import AskPanel
    s = Settings()
    s.ai_provider = "chatgpt"
    panel = AskPanel(Database(db_path()), s)
    assert panel.web_mode and panel.send_btn.text() == "Chèn vào chat"

    class View:
        paper = {"id": 1, "title": "Attention", "authors": "V", "year": 2017, "arxiv_id": "1706.03762", "doi": ""}
        sel_text = "scaled dot-product"

        def current_page(self): return 2
        def page_text(self): return "nội dung trang"
    panel.view_ref = View()
    panel.ctx_page.setChecked(True)
    got = []
    monkeypatch.setattr(panel.webchat, "show_provider", lambda p: got.append(p.key))
    monkeypatch.setattr(panel.webchat, "insert", got.append)
    panel.input.setPlainText("Nghĩa là gì?")
    panel._send_or_stop()
    assert got[0] == "chatgpt"
    assert all(x in got[1] for x in ("Nghĩa là gì?", "1706.03762", "scaled dot-product", "Nội dung trang 3", "nội dung trang"))
    assert panel.input.toPlainText() == "" and panel.proc is None
    panel._send_or_stop()                                   # ô trống nhưng đang chọn đoạn → vẫn hỏi được
    assert "Giải thích đoạn đang chọn" in got[-1] and "scaled dot-product" in got[-1]
    View.sel_text = ""
    panel._send_or_stop()
    assert "Tóm tắt" in got[-1]
    panel.ctx_page.setChecked(False)
    n = len(got)
    panel._send_or_stop()
    assert len(got) == n and "Gõ câu hỏi" in panel.status.text()
    monkeypatch.setattr(wc.shutil, "which", lambda c: "/x/claude")
    assert panel.ensure_cli() and not panel.web_mode and panel.send_btn.text() == "Gửi"
    assert json.loads((db_path().parent / "settings.json").read_text(encoding="utf-8"))["ai_provider"] == wc.CLI
    panel.webchat.shutdown()
    panel.deleteLater()
