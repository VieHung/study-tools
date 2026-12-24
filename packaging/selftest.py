"""Tự kiểm tra bản đã đóng gói: `<app> --self-test <thư mục kết quả>`.

Mở app thật với dữ liệu trống (thư mục riêng), thao tác vài bước chính, chụp ảnh, ghi result.json rồi thoát.
Dùng trong CI để chắc file phát hành chạy được — không phụ thuộc mã nguồn hay Python của máy.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path


def install(app: str) -> None:
    i = sys.argv.index("--self-test")
    out = Path(sys.argv[i + 1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    del sys.argv[i:i + 2]
    data = out / "data"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir()
    os.environ.update(PAPER_READER_HOME=str(data), QUIZ_JUDGE_DATA=str(data), CP_JUDGE_DATA=str(data),
                      QJ_HOME=str(data / "Thư viện đề"), CPJ_HOME=str(data / "Thư viện bài"))
    (data / "settings.json").write_text('{"theme": "light", "ai_provider": "claude"}', encoding="utf-8")

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    real_exec = QApplication.exec

    def run_exec(*_a):
        QTimer.singleShot(500, lambda: Runner(app, out).go())
        return real_exec()

    QApplication.exec = staticmethod(run_exec)


class Runner:
    def __init__(self, app: str, out: Path):
        from PySide6.QtWidgets import QApplication, QMainWindow
        self.app, self.out, self.log = app, out, {}
        self.w = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QMainWindow))

    def go(self) -> None:
        try:
            self.w.resize(1280, 800)
            getattr(self, self.app.replace("-", "_"))()
            self.webchat()
            ok = True
        except Exception:
            ok = False
            self.log["error"] = traceback.format_exc()
            self.shot("loi")
        (self.out / "result.json").write_text(json.dumps({"ok": ok, "app": self.app, **self.log}, ensure_ascii=False,
                                                         indent=2), encoding="utf-8")
        if not ok:
            os._exit(1)             # đang dở giữa chừng: đóng cửa sổ có thể bật hộp thoại hỏi
        from PySide6.QtWidgets import QApplication
        self.w.close()
        QApplication.exit(0)

    # ---- tiện ích
    def wait(self, what: str, cond, secs: float = 40):
        from PySide6.QtCore import QEventLoop, QTimer
        t0 = time.monotonic()
        while time.monotonic() - t0 < secs:
            v = cond()
            if v:
                self.log[what] = f"{time.monotonic() - t0:.1f}s"
                return v
            loop = QEventLoop()
            QTimer.singleShot(60, loop.quit)
            loop.exec()
        raise TimeoutError(what)

    def js(self, web, code: str):
        box = []
        getattr(web, "web", web).page().runJavaScript(code, 0, box.append)     # QuizView bọc web view trong .web
        self.wait("js", lambda: box, 15)
        return box[0]

    def shot(self, name: str) -> None:
        t = time.monotonic()
        self.wait("vẽ xong", lambda: time.monotonic() - t > 0.6)
        self.w.grab().save(str(self.out / f"{name}.png"))

    def narrow(self, center) -> None:
        """Co cửa sổ thật: cửa sổ co được, khung chính luôn đủ rộng để đọc."""
        seen = {}
        for width in (900, 720, 520):
            self.w.resize(width, 640)
            t = time.monotonic()
            self.wait("co cửa sổ", lambda: time.monotonic() - t > 0.4)
            seen[width] = [self.w.width(), center().width()]
        self.shot("5-cua-so-hep")
        self.log["cửa sổ → khung chính"] = seen
        assert all(w == real and c >= 380 for w, (real, c) in seen.items()), seen
        self.w.resize(1280, 800)

    # ---- từng app
    def paper_reader(self) -> None:
        import pymupdf
        pdf = self.out / "Bài thử.pdf"
        doc = pymupdf.open()
        for n in range(1, 4):
            doc.new_page().insert_text((72, 90), f"Self-test page {n}\nThe attention mechanism maps a query.", fontsize=16)
        doc.save(str(pdf))
        self.w.import_pdf(str(pdf))
        v = self.wait("mở PDF", lambda: self.w.current_view() if hasattr(self.w, "current_view") else self.w.view)
        assert "attention" in v.page_text()
        self.shot("1-doc-pdf")
        from paper_reader.ui.webchat import CLI
        ask = self.w.ask_panel
        ask.provider_box.select(CLI)
        self.w._show_side(ask)
        self.wait("khung Claude Code", lambda: ask.web is not None and self.js(ask.web, "typeof katex") == "object")
        self.chat = ask
        self.narrow(self.w.current_view)

    def quiz_judge(self) -> None:
        w = self.w
        assert w.entry is not None and w.entry.quiz is not None, "thiếu đề mẫu"
        v = w.view
        self.wait("trang đề", lambda: v.ready)
        self.shot("1-tong-quan")
        w._start("practice")
        self.wait("vào bài", lambda: v.attempt is not None and self.js(v, "!!document.getElementById('q_tcp')"))
        self.js(v, "document.querySelector('input[name=q_tcp][value=\"0\"]').click(); checkOne('tcp'); 1")
        self.wait("chấm câu", lambda: "tcp" in v.attempt["checked"])
        assert v.attempt["checked"]["tcp"]["grade"]["status"] == "correct"
        self.shot("2-lam-bai")
        self.narrow(lambda: v)
        v.attempt = None
        self.chat = w.chat

    def cp_judge(self) -> None:
        from cp_judge import judge, proc, verify
        w = self.w
        assert w.p is not None, "thiếu bài mẫu"
        self.log["python"] = proc.python_argv()
        p = w.p
        sol = (p.dir / "gen" / "sol.cpp").read_text(encoding="utf-8")
        assert verify.gen_input(p, 1, verify.default_args(p) or ["--n", "5"]), "gen.py không ra dữ liệu"
        if not shutil.which("g++"):
            rep = judge.judge(p)
            assert rep.verdict == "CE" and "g++" in rep.compile_log
            self.log["g++"] = "không có — báo lỗi đúng"
        else:
            p.solution_path().write_text(sol, encoding="utf-8")       # như người dùng bấm lưu trong editor
            self.wait("tự chấm khi lưu", lambda: w.last_report is not None and w.last_report.verdict == "AC", 90)
        self.shot("1-cham-bai")
        self.chat = w.chat

    def webchat(self) -> None:
        """Chat web: dán câu hỏi vào một trang giả (không phụ thuộc mạng), rồi thử tải trang thật (chỉ ghi lại)."""
        from importlib import import_module
        from PySide6.QtCore import QUrl
        wc = import_module(self.app.replace("-", "_") + ".ui.webchat")
        page = self.out / "chat.html"
        page.write_text("<!doctype html><meta charset=utf-8><h3>Trang chat giả</h3>"
                        "<div contenteditable=true style='min-height:80px;border:1px solid'></div>", encoding="utf-8")
        chat = self.chat
        (self.w._show_side(chat) if hasattr(self.w, "_show_side") else self.w.right.setCurrentWidget(chat))
        chat.provider_box.select("claude")
        web = chat.webchat
        seen = []
        web.status.connect(seen.append)
        web.show_provider(wc.Provider("fake", "Trang giả", QUrl.fromLocalFile(str(page)).toString()))
        web.insert("Câu hỏi thử: đủ dấu ế ữ ọ")
        self.wait("dán câu hỏi", lambda: any("Đã chèn" in s for s in seen))
        assert "đủ dấu ế ữ ọ" in self.js(web.web, "document.querySelector('div').innerText")
        self.shot("3-chat-gia")
        web.show_provider(wc.PROVIDERS["claude"])
        try:
            self.wait("tải claude.ai", lambda: "claude" in web.web.url().host() and web.web.title(), 25)
            self.wait("claude.ai có nội dung", lambda: self.js(web.web, "document.body ? document.body.innerText.trim().length : 0") > 40, 25)
            self.log["claude.ai"] = web.web.title()
        except TimeoutError:
            self.log["claude.ai"] = "không tải được (mạng của máy kiểm thử)"
        self.shot("4-chat-that")
