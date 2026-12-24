"""Khung giữa: trang quiz.html (tổng quan / làm bài / xem lại) trong QWebEngineView + cầu nối QWebChannel.

Trang chỉ hiển thị và thu câu trả lời; chấm điểm, lưu lượt làm, xác nhận đáp án đều ở phía Python.
"""
from __future__ import annotations

import json
import traceback

from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .. import session
from ..library import Entry
from .mdview import ASSETS, make_external_links_page_class


class Bridge(QObject):
    """Các hàm trang gọi được (window.qj.*)."""
    asked = Signal(str)              # qid — hỏi Claude về một câu
    attempt_saved = Signal(str)      # id lượt vừa nộp
    state_changed = Signal()         # xác nhận / gắn cờ
    started = Signal(str)            # chế độ vừa bắt đầu ("" = thoát)
    note_requested = Signal(str)     # qid — mở hộp sửa ghi chú

    def __init__(self, view: "QuizView"):
        super().__init__(view)
        self.view = view

    @Slot()
    def ready(self):
        self.view._on_ready()

    @Slot(str)
    def start(self, mode: str):
        self.view.start(mode)

    @Slot(str, str, result=str)
    def check(self, qid: str, resp_json: str) -> str:
        v = self.view
        if v.attempt_entry is None or v.attempt is None:
            return json.dumps({"error": "Không có lượt làm nào đang mở."})
        try:
            item = session.check(v.attempt_entry, v.attempt, qid, json.loads(resp_json))
        except Exception as ex:  # noqa: BLE001
            traceback.print_exc()
            return json.dumps({"error": f"Lỗi chấm: {ex}"}, ensure_ascii=False)
        return json.dumps(item, ensure_ascii=False)

    @Slot(str)
    def save(self, resp_json: str):
        if self.view.attempt is not None:
            try:
                self.view.attempt["responses"].update(json.loads(resp_json))
            except (ValueError, AttributeError):
                pass

    @Slot(str, bool)
    def submit(self, resp_json: str, auto: bool):
        try:
            self.view.submit(json.loads(resp_json or "{}"), auto)
        except Exception as ex:  # noqa: BLE001 — giữ lượt làm, cho nộp lại
            traceback.print_exc()
            self.view.call("submitFailed", f"Không nộp được: {ex}")

    @Slot()
    def leave(self):
        self.view.attempt = None
        self.view.attempt_entry = None
        self.view.show_overview()
        self.started.emit("")

    @Slot(str, bool)
    def confirm(self, qid: str, on: bool):
        self.view.set_key_state(qid, confirm=on)

    @Slot(str, str)
    def flag(self, qid: str, note: str):
        self.view.set_key_state(qid, flag=note)

    @Slot(str)
    def ask(self, qid: str):
        self.asked.emit(qid)

    @Slot(str)
    def note(self, qid: str):
        self.note_requested.emit(qid)

    @Slot(str, bool)
    def pin(self, qid: str, on: bool):
        self.view.set_pin(qid, on)

    @Slot()
    def pinned(self):
        self.view.show_pinned()


class QuizView(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.entry: Entry | None = None
        self.attempt: dict | None = None
        self.attempt_entry: Entry | None = None   # bản chụp đề lúc bắt đầu lượt làm (sửa file không ảnh hưởng)
        self.review_attempt: dict | None = None
        self.page = "overview"                    # trang khi không làm bài / xem lại: overview | pinned
        self.web = None
        self._ready = False
        self._queue: list[str] = []
        self.dark = False
        self.bridge = Bridge(self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self._lay = lay

    # ---- web view lười ------------------------------------------------------------------
    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        if self.web is None:
            self._create()

    def _create(self):
        from PySide6.QtWebChannel import QWebChannel
        from PySide6.QtWebEngineCore import QWebEngineSettings
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.web = QWebEngineView(self)
        page = make_external_links_page_class()(self.web)
        self.web.setPage(page)
        page.setBackgroundColor(Qt.transparent)
        s = page.settings()
        s.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        self.channel = QWebChannel(page)
        self.channel.registerObject("qj", self.bridge)
        page.setWebChannel(self.channel)
        self.web.load(QUrl.fromLocalFile(str(ASSETS / "quiz.html")))
        self._lay.addWidget(self.web)

    def _on_ready(self):
        self._ready = True
        self.web.page().runJavaScript(f"setTheme({json.dumps(self.dark)})")
        q, self._queue = self._queue, []
        for code in q:
            self.web.page().runJavaScript(code)

    @property
    def ready(self) -> bool:
        return self._ready

    def call(self, fn: str, *args):
        code = f"{fn}({', '.join(json.dumps(a, ensure_ascii=False) for a in args)})"
        if self.web is not None and self._ready:
            self.web.page().runJavaScript(code)
        else:
            pages = ("showOverview", "showAttempt", "showReview", "showEmpty", "showPinned")
            if fn in pages:
                self._queue = [c for c in self._queue if not c.startswith(tuple(f + "(" for f in pages))]
            self._queue.append(code)

    def set_dark(self, dark: bool):
        self.dark = dark
        self.call("setTheme", dark)

    # ---- hiển thị -------------------------------------------------------------------------
    @property
    def busy(self) -> bool:
        """Đang làm bài (đổi đề / tải lại sẽ mất lượt đang làm)."""
        return self.attempt is not None

    def set_entry(self, e: Entry | None):
        self.entry = e
        self.attempt = None
        self.attempt_entry = None
        self.review_attempt = None
        if e is None:
            self.call("showEmpty", "Chọn một đề ở thư viện bên trái.<br><br>Chưa có đề? Bấm <b>Soạn đề từ file…</b> "
                                   "để Claude chuyển một đề PDF thành bài luyện, hoặc <b>Nhập GIFT/JSON…</b>.")
        else:
            self.show_overview()

    def reload_entry(self, e: Entry):
        """Đề vừa đổi trên đĩa: cập nhật trang (trừ khi đang làm bài)."""
        self.entry = e
        if self.attempt is not None:
            return
        if self.review_attempt is not None and e.quiz:
            try:
                self.review_attempt = e.attempt(self.review_attempt["id"])
                self.call("showReview", session.review(e, self.review_attempt))
                return
            except (OSError, ValueError, KeyError):
                pass
        self.show_page()

    def show_overview(self):
        self.review_attempt = None
        self.page = "overview"
        if self.entry is not None:
            self.call("showOverview", session.overview(self.entry))

    def show_pinned(self):
        """Trang con "📌 Câu đã ghim" của đề (bỏ lượt đang làm nếu có — cửa sổ chính đã hỏi trước)."""
        if self.entry is None or self.entry.quiz is None:
            return
        was_busy = self.attempt is not None
        self.attempt = None
        self.attempt_entry = None
        self.review_attempt = None
        self.page = "pinned"
        self.call("showPinned", session.pinned_view(self.entry))
        if was_busy:
            self.bridge.started.emit("")

    def show_page(self):
        """Vẽ lại trang đang mở (tổng quan hoặc câu đã ghim)."""
        if self.page == "pinned" and self.entry is not None and self.entry.quiz is not None:
            self.show_pinned()
        else:
            self.show_overview()

    def start(self, mode: str):
        e = self.entry
        if e is None or e.quiz is None:
            return
        try:
            self.attempt = session.start(e, mode)
        except (ValueError, OSError, KeyError) as ex:
            self.call("showError", str(ex))
            return
        self.review_attempt = None
        self.attempt_entry = e
        self.call("showAttempt", session.attempt_view(e, self.attempt))
        self.bridge.started.emit(self.attempt["mode"])

    def submit(self, responses: dict, auto: bool):
        e, a = self.attempt_entry, self.attempt
        if e is None or a is None:
            return
        session.submit(e, a, responses, auto)   # chấm theo đề lúc bắt đầu làm
        self.attempt = None
        self.attempt_entry = None
        if self.entry is None or self.entry.quiz is None:   # đề hiện tại đang lỗi → xem lại theo bản chụp
            self.entry = e
        self.show_review(a)
        self.bridge.attempt_saved.emit(a["id"])

    def show_review(self, a: dict):
        if self.entry is None or self.entry.quiz is None:
            return
        self.attempt = None
        self.review_attempt = a
        self.call("showReview", session.review(self.entry, a))

    def set_key_state(self, qid: str, confirm: bool | None = None, flag: str | None = None):
        e = self.entry
        if e is None or e.quiz is None:
            return
        try:
            if confirm is not None:
                e.confirm(qid, confirm)
            if flag is not None:
                e.flag(qid, flag or None)
        except KeyError:
            return
        self.refresh_item(qid)

    def set_pin(self, qid: str, on: bool):
        e = self.entry
        if e is None or e.quiz is None:
            return
        e.pin(qid, on)
        self.refresh_item(qid)

    def refresh_item(self, qid: str):
        """Xác nhận / cờ / ghi chú / lịch ôn của một câu vừa đổi → vẽ lại câu đó (hoặc trang tổng quan)."""
        e = self.entry
        if e is None or e.quiz is None:
            return
        if self.attempt is not None and qid in (self.attempt.get("checked") or {}):
            snap = self.attempt_entry or e
            old = self.attempt["checked"][qid]
            item = session.review_item(snap, snap.quiz.question(qid), self.attempt["responses"].get(qid), old["grade"],
                                       old["n"], self.attempt["order"].get(qid), state=e.state())
            self.attempt["checked"][qid] = item
            self.call("updateItem", item)
        elif self.attempt is None and self.review_attempt is not None:
            self.call("showReview", session.review(e, self.review_attempt))
        elif self.attempt is None:
            self.show_page()
        self.bridge.state_changed.emit()

    def focus(self, qid: str, done=None):
        """Cuộn tới câu qid nếu đang hiện trên trang. done(bool) báo có tìm thấy không."""
        if self.web is None or not self._ready:
            if done:
                done(False)
            return
        self.web.page().runJavaScript(f"focusQuestion({json.dumps(qid)})", 0,
                                      lambda r: done(bool(r)) if done else None)

    def question_context(self, qid: str) -> str:
        """Ngữ cảnh một câu (đề, câu trả lời gần nhất, đáp án) để gửi Claude."""
        e = self.entry
        if e is None or e.quiz is None:
            return ""
        try:
            q = e.quiz.question(qid)
        except KeyError:
            return ""
        if self.attempt is not None and self.attempt_entry is not None:
            e = self.attempt_entry
            q = e.quiz.question(qid) if qid in self.attempt["qids"] else q
            resp = self.attempt.get("responses", {}).get(qid)
        elif self.review_attempt is not None:
            from ..library import current_responses
            resp = current_responses(e.quiz, self.review_attempt).get(qid)
        else:
            resp = None
        from ..grading import key_text, question_text, response_text
        return (f"Câu {qid} (dạng {q.type}) trong đề {e.slug}.\n{question_text(q)}\n"
                f"Câu trả lời của tôi: {response_text(q, resp)}\nĐáp án trong đề: {key_text(q)} "
                f"(nguồn: {e.key_source(q)})")
