"""Tab “Claude”: chat nhiều lượt với `claude -p` (stream), mỗi bài một phiên riêng.

Các nút trên toolbar (Sinh test, Viết lý thuyết, Tạo bài tương tự, Tìm bài) chỉ điền sẵn yêu cầu và gửi
vào đây — nhờ vậy khi skill cần người dùng chọn, Claude hỏi ngay trong khung chat.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QCheckBox, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .. import llm
from .. import problem as _problem
from ..judge import JudgeReport
from ..problem import Problem
from ..proc import tool_bin_dir
from .mdview import MarkdownView
from .responsive import FlowLayout
from .webchat import WebChatMixin


def build_context(p: Problem | None, report: JudgeReport | None, include_report: bool) -> str:
    root = _problem.library_root()
    lines = [f"Thư viện CP Judge: {root} (lệnh `cpj`, CPJ_HOME đã trỏ vào đây)."]
    if p is None:
        lines.append("Chưa mở bài nào.")
        return "\n".join(lines)
    lines += [f"Bài đang mở: {p.slug} — {p.title} (nguồn {p.source}{', ' + p.url if p.url else ''})",
              f"Thư mục bài: {p.dir}",
              f"File lời giải của người dùng: {p.solution_path()}",
              f"Kiểm chứng test: {p.verified.get('level')}; số test: {len(p.tests())}"]
    if include_report and report is not None:
        lines.append(f"Kết quả chấm gần nhất: {report.verdict}")
        for t in report.tests:
            if t.verdict != "AC":
                lines.append(f"- {t.name}: {t.verdict} ({t.time_ms}ms) {t.message[:300]}")
        if report.verdict == "CE":
            lines.append(report.compile_log[:2000])
    return "\n".join(lines)


def build_web_context(p: Problem | None, report: JudgeReport | None, include_report: bool) -> str:
    """Ngữ cảnh cho chat web: chép đề + code + kết quả chấm (trang web không đọc được file trên máy)."""
    if p is None:
        return ""
    def read(f: Path, limit: int) -> str:
        try:
            s = f.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return ""
        return s if len(s) <= limit else s[:limit] + "\n…(cắt bớt)"
    lines = [f"Bài: {p.title}" + (f" ({p.url})" if p.url else ""),
             f"Giới hạn: {p.time_limit_ms} ms, {p.memory_mb} MB"]
    statement, code = read(p.dir / "statement.md", 6000), read(p.solution_path(), 8000)
    if statement:
        lines.append(f"\nĐề bài:\n{statement}")
    if code:
        lines.append(f"\nCode của tôi:\n```{p.solution_path().suffix.lstrip('.')}\n{code}\n```")
    if include_report and report is not None:
        lines.append(f"\nKết quả chấm: {report.verdict}")
        bad = [t for t in report.tests if t.verdict != "AC"]
        lines += [f"- {t.name}: {t.verdict} ({t.time_ms}ms) {t.message[:300]}" for t in bad[:5]]
        if report.verdict == "CE":
            lines.append(report.compile_log[:2000])
    return "\n".join(lines)


def child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = tool_bin_dir("cpj") + os.pathsep + env.get("PATH", "")
    env["CPJ_HOME"] = str(_problem.library_root())
    return env


class ChatPanel(WebChatMixin, QWidget):
    finished = Signal()  # một lượt chat kết thúc → cửa sổ chính tải lại thư viện/bài

    def __init__(self, settings, get_problem, get_report, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self.get_problem, self.get_report = get_problem, get_report
        self.sessions: dict[str, str] = {}
        self.history: dict[str, list[dict]] = {}
        self.proc: QProcess | None = None
        self._buf = b""
        self._answer = ""
        self._pending: tuple | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(6)
        self.view = MarkdownView("chat.html")
        lay.addWidget(self.view, 1)
        bottom = QVBoxLayout()
        bottom.setContentsMargins(8, 0, 8, 0)
        self.ctx_report = QCheckBox("Kèm kết quả chấm")
        self.ctx_report.setChecked(True)
        bottom.addWidget(self.ctx_report)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Hỏi về bài này… (Ctrl+Enter để gửi)")
        self.input.setFixedHeight(76)
        bottom.addWidget(self.input)
        row = FlowLayout(align_right=True)
        self.status = QLabel("")
        self.status.setProperty("muted", True)
        self.status.setWordWrap(True)
        bottom.addWidget(self.status)
        self.new_btn = new_btn = QPushButton("Phiên mới")
        new_btn.setToolTip("Bắt đầu hội thoại mới cho bài này")
        new_btn.clicked.connect(self._new_session)
        self.send_btn = QPushButton("Gửi")
        self.send_btn.setProperty("primary", True)
        self.send_btn.clicked.connect(self._send_or_stop)
        self.init_web(lay, self.view)
        row.addWidget(self.provider_box)
        row.addWidget(new_btn)
        row.addWidget(self.browser_btn)
        row.addWidget(self.send_btn)
        bottom.addLayout(row)
        lay.addLayout(bottom)
        QShortcut(QKeySequence("Ctrl+Return"), self.input, activated=self._send_or_stop)

    # ---- phiên theo bài ------------------------------------------------------
    def _key(self) -> str:
        p = self.get_problem()
        return p.slug if p else ""

    def problem_changed(self) -> None:
        if self.busy:
            return
        p = self.get_problem()
        items = self.history.get(self._key(), [])
        self.view.call("loadHistory", items, p.title if p else "Thư viện")

    def set_dark(self, dark: bool) -> None:
        self.view.set_dark(dark)

    @property
    def busy(self) -> bool:
        return self.proc is not None

    def _new_session(self) -> None:
        if self.web_mode:
            self.webchat.new_chat()
            return
        self.sessions.pop(self._key(), None)
        self.status.setText("Phiên mới — Claude sẽ không nhớ các câu trước.")

    # ---- gửi ---------------------------------------------------------------
    def web_question(self) -> tuple[str, str]:
        return (self.input.toPlainText().strip(),
                build_web_context(self.get_problem(), self.get_report(), self.ctx_report.isChecked()))

    def web_default_question(self) -> str:
        if self.get_problem() is None:
            return ""
        r = self.get_report()
        if r is None or not self.ctx_report.isChecked() or r.verdict in ("NOTESTS", "CANCELLED"):
            return "Gợi ý hướng làm bài này, chưa đưa lời giải đầy đủ."
        if r.verdict == "AC":
            return "Nhận xét code của tôi: độ phức tạp, chỗ nào viết gọn hoặc nhanh hơn được."
        return f"Vì sao code của tôi bị {r.verdict}? Chỉ ra chỗ sai và gợi ý cách sửa."

    def prefill_and_send(self, text: str) -> None:
        """Các nút trên toolbar đều sửa file trong thư viện → luôn cần Claude Code."""
        if self.busy:
            self.status.setText("Claude đang trả lời, đợi xong hoặc bấm Dừng.")
            return
        if not self.ensure_cli():
            return
        self.input.setPlainText(text)
        self.send()

    def _send_or_stop(self) -> None:
        if self.busy:
            if self.proc:
                self.proc.kill()
        else:
            self.send()

    def send(self) -> None:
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
        p = self.get_problem()
        ctx = build_context(p, self.get_report(), self.ctx_report.isChecked())
        key = self._key()
        self._pending = (key, q)
        self._answer = ""
        self._buf = b""
        self.view.call("ask", q, "kèm bài " + key if key else "")

        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(llm.workdir(p))
        env = QProcessEnvironment()
        for k, v in child_env().items():
            env.insert(k, v)
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(lambda _e: self.status.setText("Không chạy được Claude CLI."))
        self.proc.start(exe, llm.build_args(self.sessions.get(key), add_dirs=llm.default_add_dirs()))
        self.proc.write(f"{q}\n\n<context>\n{ctx}\n</context>".encode("utf-8"))
        self.proc.closeWriteChannel()
        self.input.clear()
        self.send_btn.setText("Dừng")
        self.send_btn.setProperty("primary", False)
        self.send_btn.style().polish(self.send_btn)
        self.status.setText("")

    def _read(self) -> None:
        if not self.proc:
            return
        self._buf += bytes(self.proc.readAllStandardOutput())
        *lines, self._buf = self._buf.split(b"\n")
        for raw in lines:
            for ev in llm.parse_event(raw.decode("utf-8", "replace")):
                self._handle(ev)

    def _handle(self, ev: tuple) -> None:
        kind = ev[0]
        key = self._pending[0] if self._pending else ""
        if kind == "session":
            self.sessions[key] = ev[1]
        elif kind == "thinking":
            self.view.call("status", "Đang suy nghĩ…")
        elif kind == "segment":
            self.view.call("newSegment")
        elif kind == "text":
            self._answer += ev[1]
            self.view.call("textDelta", ev[1])
        elif kind == "tool":
            self.view.call("step", ev[1])
            self.view.call("status", ev[1] + "…")
        elif kind == "tool_result":
            self.view.call("status", "Đang suy nghĩ…")
        elif kind == "result" and self._pending:
            text, sid, is_error, ms = ev[1], ev[2], ev[3], ev[4]
            if sid:
                self.sessions[key] = sid
            if is_error:
                self.view.call("fail", text[:400] or "Claude báo lỗi.")
            else:
                answer = text or self._answer
                t = f"{datetime.now():%H:%M}"
                self.history.setdefault(key, []).append({"q": self._pending[1], "a": answer, "t": t})
                self.view.call("finish", answer, f"{t} · {ms / 1000:.0f}s")
            self._pending = None

    def _finished(self, code, _status) -> None:
        self._read()
        if self._pending:
            err = bytes(self.proc.readAllStandardError()).decode("utf-8", "replace").strip()
            self.view.call("fail", "Đã dừng." if code != 0 and not err
                           else (err[:400] or f"Claude thoát (mã {code})."))
            self._pending = None
        self.proc.deleteLater()
        self.proc = None
        self._idle_button()
        self.send_btn.setProperty("primary", True)
        self.send_btn.style().polish(self.send_btn)
        self.finished.emit()
