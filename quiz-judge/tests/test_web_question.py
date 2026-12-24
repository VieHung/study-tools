"""Hỏi về một câu bằng chat web: phải kèm đủ đề + đáp án, không lộ đường dẫn trên máy; việc sửa file cần CLI."""
import shutil

from test_app_smoke import SEED
from test_responsive import app

from quiz_judge import library
from quiz_judge.ui import webchat as wc
from quiz_judge.ui.chat import build_web_context


def window(monkeypatch, provider, cli):
    app()
    monkeypatch.setattr(wc.shutil, "which", lambda c: "/x/claude" if cli else None)
    from quiz_judge.config import Settings
    from quiz_judge.ui.mainwindow import MainWindow
    raw, _w, img = library.read_source(SEED / "demo-5-dang")
    library.create("demo", raw, images_from=img)
    s = Settings()
    s.ai_provider = provider
    w = MainWindow(s)
    w.open_quiz("demo")
    return w


def test_ask_question_on_web(tmp_lib, monkeypatch):
    w = window(monkeypatch, "gemini", cli=False)
    got = []
    monkeypatch.setattr(w.chat.webchat, "show_provider", lambda p: None)
    monkeypatch.setattr(w.chat.webchat, "insert", got.append)
    q = next(q for q in w.entry.quiz.questions if q.type in ("single", "multiple"))
    w.ask_about_question(q.id)
    assert len(got) == 1
    assert q.text in got[0] and all(o.text in got[0] for o in q.options)
    assert "Đáp án trong đề" in got[0] and "skill" not in got[0]
    assert str(tmp_lib) not in got[0]
    assert w.right.currentWidget() is w.chat

    assert w.chat.web_default_question() == ""                  # chưa làm lượt nào → không tự bịa câu hỏi
    items = {x.id: {"status": "wrong"} for x in w.entry.quiz.questions}
    last = {"result": {"score": 0, "max": 10, "items": items}, "responses": {}}
    monkeypatch.setattr(type(w.entry), "attempts", lambda self: [last])
    w.chat.send()                                               # ô trống + có lượt làm sai → hỏi về các câu sai
    assert len(got) == 2 and "vì sao tôi sai" in got[1] and "chưa đúng" in got[1]
    got.pop()

    w.ask_claude("Dùng skill qj-kiem-tra cho đề {slug}.")       # sửa file: web không làm được, máy không có CLI
    assert len(got) == 1 and "Claude Code CLI" in w.chat.status.text()
    w.close()


def test_web_context_lists_wrong_answers(tmp_lib):
    shutil.copytree(SEED / "demo-5-dang", tmp_lib / "demo")
    e = library.get("demo")
    assert e.title in build_web_context(e, True)
    assert str(tmp_lib) not in build_web_context(e, True)


def test_seed_first_run_and_rule_path(tmp_path, monkeypatch):
    from quiz_judge import llm, proc
    root = tmp_path / "Thư viện"
    monkeypatch.setenv("QJ_HOME", str(root))
    monkeypatch.setattr(proc, "bundle_dir", lambda: SEED.parent)
    library.seed_first_run()
    assert library.get("demo-5-dang").quiz is not None
    assert "Write(//c/Users/A B/thi/**)" in llm.disallowed(["C:\\Users\\A B\\thi"])
    assert "Edit(//home/u/exams/**)" in llm.disallowed(["/home/u/exams/"])
