"""Tab “Hỏi AI”: Claude Code trong app, hoặc chat web Claude / ChatGPT / Gemini (webchat.py).

Phần Claude Code: chat dạng bong bóng, stream câu trả lời, hiện trạng thái suy nghĩ / tìm web,
render Markdown + công thức (KaTeX) trong QWebEngineView. Gọi `claude -p` qua QProcess."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import QCheckBox, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .. import llm
from .responsive import FlowLayout
from .webchat import WebChatMixin

ASSETS = Path(__file__).resolve().parent.parent / "assets"
# Khung chat bị ẩn quá lâu (đổi sang tab khác / đóng dock) thì huỷ web view: renderer Chromium
# thoát và trả lại toàn bộ RAM; mở lại thì tạo mới (< 1 giây).
RELEASE_WEB_AFTER_MS = 120_000
_NOTHING = object()  # chưa hiện lịch sử của bài nào


def enable_renderer_gc() -> None:
    """Cho chat.html gọi `gc()` sau khi đổi bài / trả lời xong. Mỗi lần dựng DOM (marked + KaTeX) để lại
    hàng chục MB rác mà Chromium chỉ dọn khi máy đã thiếu RAM → renderer phình tới cả GB; gọi gc chủ
    động giữ nó ~200 MB. Phải gọi trước khi QtWebEngine khởi động (trước QApplication)."""
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--expose-gc" in flags:
        return
    if "--js-flags=" in flags:  # Chromium chỉ nhận --js-flags cuối cùng → gộp vào cái đã có
        flags = flags.replace("--js-flags=", "--js-flags=--expose-gc,", 1)
    else:
        flags = f"{flags} --js-flags=--expose-gc".strip()
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = flags


def _make_page_class():
    from PySide6.QtWebEngineCore import QWebEnginePage

    class ExternalLinksPage(QWebEnginePage):
        """Mở link trong trình duyệt hệ thống thay vì trong khung chat."""

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
            if nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
                QDesktopServices.openUrl(url)
                return False
            return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    return ExternalLinksPage


class AskPanel(WebChatMixin, QWidget):
    def __init__(self, db, settings):
        super().__init__()
        self.db, self.settings = db, settings
        self.view_ref = None
        self.sessions: dict = {}
        self.proc: QProcess | None = None
        self.dark = False
        self.web = None
        self._ready = False
        self._queue: list[str] = []
        self._buf = b""
        self._answer = ""
        self._pending: tuple | None = None
        self.pending_selection = ""
        self._shown = _NOTHING  # id bài đang hiện lịch sử trong web view
        self._release_timer = QTimer(self)
        self._release_timer.setSingleShot(True)
        self._release_timer.setInterval(RELEASE_WEB_AFTER_MS)
        self._release_timer.timeout.connect(self._release_web)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(6)
        cli = QWidget()
        self.web_holder = QVBoxLayout(cli)
        self.web_holder.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(cli, 1)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(8, 0, 8, 0)
        row = FlowLayout()
        self.ctx_sel = QCheckBox("Kèm đoạn đang chọn")
        self.ctx_sel.setChecked(True)
        self.ctx_page = QCheckBox("Kèm trang hiện tại")
        row.addWidget(self.ctx_sel)
        row.addWidget(self.ctx_page)
        bottom.addLayout(row)
        self.sel_label = QLabel("")
        self.sel_label.setProperty("muted", True)
        self.sel_label.setWordWrap(True)
        self.sel_label.hide()
        bottom.addWidget(self.sel_label)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Hỏi về bài đang đọc… (Ctrl+Enter để gửi)")
        self.input.setFixedHeight(76)
        bottom.addWidget(self.input)
        self.status = QLabel("")
        self.status.setProperty("muted", True)
        self.status.setWordWrap(True)
        bottom.addWidget(self.status)
        row2 = FlowLayout(align_right=True)
        self.new_btn = new_btn = QPushButton("Phiên mới")
        new_btn.setToolTip("Bắt đầu hội thoại mới (Claude không nhớ các câu trước)")
        new_btn.clicked.connect(self._new_session)
        self.send_btn = QPushButton("Gửi")
        self.send_btn.setProperty("primary", True)
        self.send_btn.clicked.connect(self._send_or_stop)
        self.init_web(lay, cli)
        row2.addWidget(self.provider_box)
        row2.addWidget(new_btn)
        row2.addWidget(self.browser_btn)
        row2.addWidget(self.send_btn)
        bottom.addLayout(row2)
        lay.addLayout(bottom)
        QShortcut(QKeySequence("Ctrl+Return"), self.input, activated=self._send_or_stop)

    # ---- web view (tạo khi tab được mở, huỷ khi ẩn lâu — Chromium rất tốn RAM) ----
    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        self._release_timer.stop()
        self._show_cli_web()

    def _show_cli_web(self):
        if self.web_mode:
            return
        if self.web is None:
            self._create_web()
        else:
            self._render_history()  # bài có thể đã đổi trong lúc khung chat bị ẩn

    def _apply_provider(self):
        super()._apply_provider()
        if self.web_mode:
            self._release_web()     # chỉ giữ một trang Chromium: khung Claude Code nhường RAM cho chat web
        elif self.isVisible():
            self._show_cli_web()

    def hideEvent(self, ev):  # noqa: N802
        super().hideEvent(ev)
        if self.web is not None:
            self._release_timer.start()

    def _release_web(self):
        if self.web is None or self.busy or (self.isVisible() and not self.web_mode):
            return
        self.web_holder.removeWidget(self.web)
        self.web.deleteLater()
        self.web = None
        self._ready = False
        self._queue.clear()
        self._shown = _NOTHING

    def _create_web(self):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self._shown = _NOTHING
        self.web = QWebEngineView(self)
        page = _make_page_class()(self.web)
        self.web.setPage(page)
        page.setBackgroundColor(Qt.transparent)
        self.web.setContextMenuPolicy(Qt.NoContextMenu)
        self.web.loadFinished.connect(self._loaded)
        self.web.load(QUrl.fromLocalFile(str(ASSETS / "chat.html")))
        self.web_holder.addWidget(self.web)

    def _loaded(self, ok: bool):
        self._ready = ok
        self._js(f"setTheme({json.dumps(self.dark)})", front=True)
        self._render_history()
        q, self._queue = self._queue, []
        for code in q:
            self.web.page().runJavaScript(code)

    def _js(self, code: str, front: bool = False):
        if self.web is not None and self._ready:
            self.web.page().runJavaScript(code)
        elif front:
            self._queue.insert(0, code)
        else:
            self._queue.append(code)

    def _call(self, fn: str, *args):
        self._js(f"{fn}({', '.join(json.dumps(a, ensure_ascii=False) for a in args)})")

    def set_dark(self, dark: bool):
        self.dark = dark
        self._call("setTheme", dark)

    # ---- history ---------------------------------------------------------
    def set_view(self, view):
        self.view_ref = view
        self._render_history()

    def _pid(self):
        return self.view_ref.paper["id"] if self.view_ref else None

    def _render_history(self):
        """Chỉ dựng lại khi khung chat đang hiện và bài đã đổi: hàm này chạy mỗi lần chuyển tab PDF,
        và mỗi lần dựng lại (marked + KaTeX) để lại rất nhiều rác trong renderer."""
        if self.web is None or not self._ready or self.busy or not self.isVisible():
            return
        pid = self._pid()
        if pid == self._shown:
            return
        items = [{"q": r["question"], "a": r["answer"], "t": r["created_at"][11:16]}
                 for r in self.db.qa(pid)[-40:]]
        title = self.view_ref.paper["title"] if self.view_ref else ""
        self._shown = pid
        self._call("loadHistory", items, title, pid)

    @property
    def busy(self) -> bool:
        return self.proc is not None

    def _new_session(self):
        if self.web_mode:
            self.webchat.new_chat()
            return
        self.sessions.pop(self._pid(), None)
        self.status.setText("Phiên mới — Claude sẽ không nhớ các câu hỏi trước.")

    def prefill(self, selection: str):
        self.pending_selection = selection
        self.ctx_sel.setChecked(True)
        short = selection if len(selection) < 160 else selection[:157] + "…"
        self.sel_label.setText(f"Đoạn chọn: “{short}”")
        self.sel_label.show()
        if not self.input.toPlainText().strip():
            self.input.setPlainText("Giải thích đoạn này: ")
        self.input.setFocus()
        cur = self.input.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        self.input.setTextCursor(cur)

    # ---- gửi / dừng ------------------------------------------------------
    def _send_or_stop(self):
        if self.busy:
            self._stop()
        else:
            self.send()

    def _context(self) -> tuple[list[str], list[str]]:
        """(các đoạn ngữ cảnh, nhãn hiện cạnh câu hỏi) theo hai ô “Kèm…”."""
        ctx, labels = [], []
        v = self.view_ref
        if v:
            p = v.paper
            ctx.append(f"Bài báo đang đọc: {p['title']} ({p['authors']}, {p['year'] or ''})"
                       + (f" arXiv:{p['arxiv_id']}" if p["arxiv_id"] else "")
                       + (f" DOI:{p['doi']}" if p["doi"] else ""))
            sel = self.pending_selection or v.sel_text
            if self.ctx_sel.isChecked() and sel:
                ctx.append(f"Đoạn đang chọn:\n{sel}")
                labels.append("kèm đoạn chọn")
            if self.ctx_page.isChecked():
                pg = v.current_page()
                ctx.append(f"Nội dung trang {pg + 1}:\n{v.page_text()[:6000]}")
                labels.append(f"kèm trang {pg + 1}")
        return ctx, labels

    def web_question(self) -> tuple[str, str]:
        return self.input.toPlainText().strip(), "\n\n".join(self._context()[0])

    def web_default_question(self) -> str:
        v = self.view_ref
        if v and self.ctx_sel.isChecked() and (self.pending_selection or v.sel_text):
            return "Giải thích đoạn đang chọn cho dễ hiểu, nói rõ các ký hiệu và thuật ngữ."
        if v and self.ctx_page.isChecked():
            return "Tóm tắt và giải thích nội dung trang này."
        return ""

    def web_sent(self):
        self.input.clear()
        self.pending_selection = ""
        self.sel_label.hide()

    def send(self):
        if self.web_mode and not self.busy:
            self.send_web()
            return
        q = self.input.toPlainText().strip()
        if not q or self.busy:
            return
        exe = shutil.which(self.settings.claude_cmd)
        if not exe:
            self.status.setText(f"Không tìm thấy lệnh `{self.settings.claude_cmd}` — cài Claude Code, hoặc chọn chat web ở ô bên dưới.")
            return
        if self.web is None:
            self._create_web()
        ctx, labels = self._context()
        pid = self._pid()
        self._pending = (pid, q)
        self._answer = ""
        self._buf = b""
        self._call("ask", q, " · ".join(labels))

        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(llm.workdir())
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(lambda _e: self.status.setText("Không chạy được Claude CLI."))
        self.proc.start(exe, llm.build_args(self.sessions.get(pid)))
        self.proc.write(llm.build_prompt(q, "\n\n".join(ctx)).encode("utf-8"))
        self.proc.closeWriteChannel()

        self.input.clear()
        self.pending_selection = ""
        self.sel_label.hide()
        self.send_btn.setText("Dừng")
        self.send_btn.setProperty("primary", False)
        self.send_btn.style().polish(self.send_btn)
        self.status.setText("")

    def _stop(self):
        if self.proc:
            self.proc.kill()

    def _read(self):
        if not self.proc:
            return
        self._buf += bytes(self.proc.readAllStandardOutput())
        *lines, self._buf = self._buf.split(b"\n")
        for raw in lines:
            for ev in llm.parse_event(raw.decode("utf-8", "replace")):
                self._handle(ev)

    def _handle(self, ev: tuple):
        kind = ev[0]
        pid = self._pending[0] if self._pending else None
        if kind == "session":
            self.sessions[pid] = ev[1]
        elif kind == "thinking":
            self._call("status", "Đang suy nghĩ…")
        elif kind == "segment":
            self._call("newSegment")
        elif kind == "text":
            self._answer += ev[1]
            self._call("textDelta", ev[1])
        elif kind == "tool":
            self._call("step", ev[1])
            self._call("status", ev[1].split(":")[0].replace("🔎 Tìm web", "Đang tìm web")
                       .replace("🌐 Đọc", "Đang đọc trang") + "…")
        elif kind == "tool_result":
            self._call("status", "Đang suy nghĩ…")
        elif kind == "result":
            text, sid, is_error, ms = ev[1], ev[2], ev[3], ev[4]
            if sid:
                self.sessions[pid] = sid
            if is_error:
                self._call("fail", text[:400] or "Claude báo lỗi.")
            else:
                answer = text or self._answer
                meta = f"{datetime.now():%H:%M} · {ms / 1000:.0f}s"
                self.db.add_qa(pid, self._pending[1], answer)
                self._call("finish", answer, meta)
            self._pending = None

    def _finished(self, code, _status):
        self._read()
        if self._pending:  # kết thúc mà không có sự kiện result
            err = bytes(self.proc.readAllStandardError()).decode("utf-8", "replace").strip()
            self._call("fail", "Đã dừng." if code != 0 and not err else (err[:400] or f"Claude thoát (mã {code})."))
            self._pending = None
        self.proc.deleteLater()
        self.proc = None
        self._idle_button()
        self.send_btn.setProperty("primary", True)
        self.send_btn.style().polish(self.send_btn)
        if self._shown != self._pid():
            self._render_history()  # lịch sử bị bỏ qua lúc đang trả lời (hoặc đã đổi bài)
        if not self.isVisible() and self.web is not None:
            self._release_timer.start()
