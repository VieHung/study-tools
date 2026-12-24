"""Tab “Claude”: chat nhiều lượt với `claude -p` (stream), mỗi đề một phiên riêng.

Các nút trên toolbar (Soạn đề từ file, Giải thích, Kiểm tra đáp án, Tạo đề…) chỉ điền sẵn yêu cầu và gửi
vào đây — khi skill cần người dùng chọn, Claude hỏi ngay trong khung chat.
"""
from __future__ import annotations

import os
import shutil
from datetime import datetime

from PySide6.QtCore import QProcess, QProcessEnvironment, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QCheckBox, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from .. import library, llm
from ..grading import STATUS_NAMES, key_text, question_text, response_text
from ..library import Entry
from ..proc import tool_bin_dir
from .mdview import MarkdownView
from .responsive import FlowLayout
from .webchat import WebChatMixin


def build_context(e: Entry | None, include_last: bool, extra: str = "") -> str:
    root = library.library_root()
    lines = [f"Thư viện Quiz Judge: {root} (lệnh `qj`, QJ_HOME đã trỏ vào đây; đặc tả đề: `qj format`)."]
    if e is None:
        lines.append("Chưa mở đề nào.")
    else:
        lines += [f"Đề đang mở: {e.slug} — {e.title} (môn {e.subject or '-'})", f"File đề: {e.path}"]
        if e.errors:
            lines.append("Đề đang LỖI:\n" + "\n".join(f"- {x}" for x in e.errors[:15]))
        if e.quiz:
            k = e.key_summary()
            lines.append(f"{len(e.quiz.questions)} câu; đáp án: {k['doc']} từ tài liệu, {k['claude']} Claude giải "
                         f"(chưa xác nhận), {k['user']} người dùng đã xác nhận.")
            done = [a for a in e.attempts() if a.get("result")]
            if include_last and done:
                a = done[-1]
                r = a["result"]
                lines.append(f"Lượt làm gần nhất ({a['mode']}, {a['finished']}): {r['score']:g}/{r['max']:g} "
                             f"({r['percent']:g}%). Các câu chưa đúng:")
                n = 0
                for qid, g in r["items"].items():
                    if g["status"] == "correct":
                        continue
                    try:
                        q = e.quiz.question(qid)
                    except KeyError:
                        continue
                    lines.append(f"- {qid} [{STATUS_NAMES[g['status']]}]: trả lời “{response_text(q, a['responses'].get(qid))}”"
                                 f" — đáp án “{key_text(q)}”")
                    n += 1
                    if n >= 25:
                        lines.append("- …")
                        break
            notes = e.notes().strip()
            if notes:
                cut = notes if len(notes) <= 3000 else notes[:3000] + "\n…(còn nữa, đọc file)"
                lines.append(f"Ghi chú của người dùng ({e.notes_file}):\n{cut}")
            qn = e.qnotes()
            if qn:
                lines.append("Ghi chú theo câu: " + "; ".join(f"{k}: {v['text'][:200]}" for k, v in list(qn.items())[:20]))
            due = e.due()
            if due:
                lines.append(f"Câu đến hạn ôn hôm nay: {', '.join(due[:30])}")
            pinned = e.pinned()
            if pinned:
                lines.append(f"Câu người dùng đã ghim 📌 ({len(pinned)}): {', '.join(pinned[:40])}")
    if extra:
        lines.append(extra)
    return "\n".join(lines)


def build_web_context(e: Entry | None, include_last: bool, extra: str = "") -> str:
    """Ngữ cảnh cho chat web: không đọc được file nên phải chép hẳn đề câu hỏi vào; không gửi đường dẫn trên máy."""
    if e is None:
        return extra
    lines = [f"Đề trắc nghiệm: {e.title}" + (f" (môn {e.subject})" if e.subject else "")]
    if extra:                       # hỏi về một câu cụ thể → chỉ cần câu đó
        return "\n".join([*lines, extra])
    done = [a for a in e.attempts() if a.get("result")] if e.quiz else []
    if include_last and done:
        a = done[-1]
        r = a["result"]
        lines.append(f"Lượt làm gần nhất: {r['score']:g}/{r['max']:g} điểm. Các câu chưa đúng:")
        wrong = [(q, g) for q in e.quiz.questions if (g := r["items"].get(q.id)) and g["status"] != "correct"]
        for q, g in wrong[:8]:
            lines.append(f"\n[{STATUS_NAMES[g['status']]}] {question_text(q)}\n"
                         f"Tôi trả lời: {response_text(q, a['responses'].get(q.id))}\nĐáp án: {key_text(q)}")
        if len(wrong) > 8:
            lines.append(f"\n(còn {len(wrong) - 8} câu chưa đúng khác)")
    return "\n".join(lines)


def child_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = tool_bin_dir("qj") + os.pathsep + env.get("PATH", "")
    env["QJ_HOME"] = str(library.library_root())
    env["QJ_CLAUDE"] = "1"   # `qj confirm` từ chối chạy trong phiên Claude
    return env


class ChatPanel(WebChatMixin, QWidget):
    finished = Signal()  # một lượt chat kết thúc → cửa sổ chính tải lại thư viện/đề

    def __init__(self, settings, get_entry, parent: QWidget | None = None, flush_notes=None):
        super().__init__(parent)
        self.settings = settings
        self.get_entry = get_entry
        self.flush_notes = flush_notes
        self.sessions: dict[str, str] = {}
        self.history: dict[str, list[dict]] = {}
        self.proc: QProcess | None = None
        self._buf = b""
        self._answer = ""
        self._pending: tuple | None = None
        self._extra = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(6)
        self.view = MarkdownView("chat.html")
        lay.addWidget(self.view, 1)
        bottom = QVBoxLayout()
        bottom.setContentsMargins(8, 0, 8, 0)
        self.ctx_last = QCheckBox("Kèm kết quả lượt làm gần nhất")
        self.ctx_last.setChecked(True)
        bottom.addWidget(self.ctx_last)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Hỏi về đề này… (Ctrl+Enter để gửi)")
        self.input.setFixedHeight(76)
        bottom.addWidget(self.input)
        row = FlowLayout(align_right=True)
        self.status = QLabel("")
        self.status.setProperty("muted", True)
        self.status.setWordWrap(True)
        bottom.addWidget(self.status)
        self.new_btn = new_btn = QPushButton("Phiên mới")
        new_btn.setToolTip("Bắt đầu hội thoại mới cho đề này")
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

    def _key(self) -> str:
        e = self.get_entry()
        return e.slug if e else ""

    def entry_changed(self) -> None:
        if self.busy:
            return
        e = self.get_entry()
        self.view.call("loadHistory", self.history.get(self._key(), []), e.title if e else "Thư viện")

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

    def web_question(self) -> tuple[str, str]:
        ctx = build_web_context(self.get_entry(), self.ctx_last.isChecked(), self._extra)
        return self.input.toPlainText().strip(), ctx

    def web_default_question(self) -> str:
        if self._extra:
            return "Giải thích câu này: vì sao đáp án đúng, các lựa chọn khác sai ở đâu."
        e = self.get_entry()
        done = [a for a in e.attempts() if a.get("result")] if e is not None and e.quiz else []
        if self.ctx_last.isChecked() and done and done[-1]["result"]["score"] < done[-1]["result"]["max"]:
            return "Giải thích vì sao tôi sai các câu này và cách nhớ để lần sau làm đúng."
        return ""

    def web_sent(self) -> None:
        self.input.clear()
        self._extra = ""

    def prefill_and_send(self, text: str, extra: str = "", web_text: str = "") -> None:
        """`web_text`: câu hỏi dùng cho chat web; để trống nếu việc này phải sửa file (chỉ Claude Code làm được)."""
        if self.busy:
            self.status.setText("Claude đang trả lời, đợi xong hoặc bấm Dừng.")
            return
        if self.web_mode and web_text:
            text = web_text
        elif not self.ensure_cli():
            return
        self.input.setPlainText(text)
        self._extra = extra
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
        if self.flush_notes:
            self.flush_notes()   # Claude đọc notes.md mới nhất
        e = self.get_entry()
        ctx = build_context(e, self.ctx_last.isChecked(), self._extra)
        self._extra = ""
        key = self._key()
        self._pending = (key, q)
        self._answer = ""
        self._buf = b""
        self.view.call("ask", q, "kèm đề " + key if key else "")

        self.proc = QProcess(self)
        self.proc.setWorkingDirectory(llm.workdir())
        env = QProcessEnvironment()
        for k, v in child_env().items():
            env.insert(k, v)
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(lambda _e: self.status.setText("Không chạy được Claude CLI."))
        self.proc.start(exe, llm.build_args(self.sessions.get(key), add_dirs=llm.default_add_dirs(self.settings)))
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
