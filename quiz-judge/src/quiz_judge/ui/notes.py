"""Tab “Ghi chú” (kiểu Paper Reader): ghi chú chung của đề (notes.md, tự lưu, xem trước, xuất .md) +
danh sách ghi chú theo câu (bấm để nhảy tới câu) + hộp thoại sửa ghi chú một câu."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QListWidget,
                               QListWidgetItem, QMenu, QPlainTextEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from .. import session
from ..library import Entry
from .mdview import MarkdownView
from .responsive import FlowLayout

TEMPLATE = "\n\n\n".join(f"## {h}" for h in (
    "Kiến thức trọng tâm", "Công thức / số liệu cần nhớ", "Bẫy hay gặp", "Câu cần ôn lại")) + "\n"


def _label(text: str, muted: bool = False, h: bool = False) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    if muted:
        lb.setProperty("muted", True)
    if h:
        lb.setProperty("h", True)
    return lb


def plain(md: str, n: int = 160) -> str:
    """Markdown → một dòng chữ ngắn để hiện trong danh sách."""
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "[hình]", md)
    s = re.sub(r"[`*_#>]|\$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


class NoteDialog(QDialog):
    """Sửa ghi chú của một câu. Lưu rỗng = xoá ghi chú."""

    def __init__(self, title: str, question: str, key: str, note: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 420)
        lay = QVBoxLayout(self)
        q = _label(plain(question, 600))
        lay.addWidget(q)
        lay.addWidget(_label(f"Đáp án: {plain(key, 300)}", muted=True))
        self.edit = QPlainTextEdit(note)
        self.edit.setPlaceholderText("Ghi chú của bạn cho câu này: vì sao sai, mẹo nhớ, kiến thức liên quan…\n"
                                     "Hỗ trợ Markdown và công thức $...$.")
        lay.addWidget(self.edit, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText("Lưu")
        bb.button(QDialogButtonBox.Cancel).setText("Huỷ")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.edit.setFocus()

    def text(self) -> str:
        return self.edit.toPlainText()


class NotesPanel(QWidget):
    focus_question = Signal(str)
    edit_note = Signal(str)
    delete_note = Signal(str)
    ask_claude = Signal(str)
    sheet_requested = Signal()   # Claude soạn tờ ôn tập vào notes.md

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.entry: Entry | None = None
        self._loading = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self.flush)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        split = QSplitter(Qt.Vertical)
        lay.addWidget(split, 1)

        # --- ghi chú chung ---
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 0, 0, 0)
        head = FlowLayout()
        title = _label("Ghi chú", h=True)
        title.setWordWrap(False)
        head.addWidget(title)
        self.btn_tpl = QPushButton("Chèn khung")
        self.btn_tpl.setToolTip("Chèn khung ôn thi: kiến thức trọng tâm, công thức, bẫy hay gặp, câu cần ôn lại")
        self.btn_tpl.clicked.connect(self._insert_template)
        self.btn_preview = QPushButton("Xem")
        self.btn_preview.setCheckable(True)
        self.btn_preview.setToolTip("Xem trước dạng Markdown (có công thức)")
        self.btn_preview.toggled.connect(self._toggle_preview)
        self.btn_sheet = QPushButton("✨ Tờ ôn tập")
        self.btn_sheet.setToolTip("Claude đọc đề, câu bạn hay sai và ghi chú của bạn, rồi VIẾT THÊM tờ ôn tập vào cuối "
                                  "ghi chú (không xoá nội dung cũ)")
        self.btn_sheet.clicked.connect(lambda: (self.flush(), self.sheet_requested.emit()))
        for b in (self.btn_tpl, self.btn_preview, self.btn_sheet):
            head.addWidget(b)
        tv.addLayout(head)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Gõ ghi chú ôn tập cho đề này — tự động lưu vào notes.md trong thư mục đề.\n\n"
                                       "Hỗ trợ Markdown (# tiêu đề, - gạch đầu dòng, **đậm**) và công thức $...$.")
        self.editor.textChanged.connect(self._changed)
        tv.addWidget(self.editor, 1)
        self.preview = MarkdownView("statement.html")
        self.preview.hide()
        tv.addWidget(self.preview, 1)
        row = QHBoxLayout()
        self.saved = _label("", muted=True)
        row.addWidget(self.saved, 1)
        self.btn_export = QPushButton("Xuất .md")
        self.btn_export.setToolTip("Lưu ghi chú chung + ghi chú theo câu (kèm đề, đáp án) thành một file Markdown")
        self.btn_export.clicked.connect(self.export_md)
        row.addWidget(self.btn_export)
        tv.addLayout(row)
        split.addWidget(top)

        # --- ghi chú theo câu ---
        bottom = QWidget()
        bv = QVBoxLayout(bottom)
        bv.setContentsMargins(0, 8, 0, 0)
        bv.addWidget(_label("Ghi chú theo câu", h=True))
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Lọc ghi chú…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(lambda _t: self.refresh_list())
        bv.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(lambda it: self.focus_question.emit(it.data(Qt.UserRole)))
        self.list.itemDoubleClicked.connect(lambda it: self.edit_note.emit(it.data(Qt.UserRole)))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        bv.addWidget(self.list, 1)
        self.empty = _label("Chưa có ghi chú theo câu. Bấm 📝 Ghi chú ở một câu (trang xem lại, hoặc sau khi "
                            "Kiểm tra khi luyện tập).", muted=True)
        bv.addWidget(self.empty)
        split.addWidget(bottom)
        split.setSizes([480, 420])
        self._set_enabled(False)

    # ---- ghi chú chung -------------------------------------------------------------------------
    def _set_enabled(self, on: bool) -> None:
        for w in (self.editor, self.btn_tpl, self.btn_preview, self.btn_sheet, self.btn_export, self.filter):
            w.setEnabled(on)

    def _changed(self) -> None:
        if self._loading or self.entry is None:
            return
        self.saved.setText("Đang lưu…")
        self._timer.start()

    @property
    def dirty(self) -> bool:
        return self._timer.isActive()

    def flush(self) -> None:
        self._timer.stop()
        if self.entry is not None and not self._loading:
            text = self.editor.toPlainText()
            if text != self.entry.notes():
                self.entry.save_notes(text)
                self.saved.setText("Đã lưu ✓  (notes.md)")

    def _insert_template(self) -> None:
        cur = self.editor.textCursor()
        if self.editor.toPlainText().strip():
            cur.movePosition(cur.MoveOperation.End)
            cur.insertText("\n\n" + TEMPLATE)
        else:
            cur.insertText(TEMPLATE)
        self.editor.setFocus()

    def _toggle_preview(self, on: bool) -> None:
        if on:
            self.preview.show_doc(self.editor.toPlainText() or "_Chưa có ghi chú._")
        self.preview.setVisible(on)
        self.editor.setVisible(not on)
        self.btn_preview.setText("Sửa" if on else "Xem")

    def set_dark(self, dark: bool) -> None:
        self.preview.set_dark(dark)

    def set_entry(self, e: Entry | None) -> None:
        if self.dirty:
            self.flush()
        self.entry = e
        self._load_text()
        self.saved.setText("")
        self._set_enabled(e is not None)
        self.refresh_list()

    def reload(self, e: Entry | None) -> None:
        """Đề / notes.md đổi trên đĩa (Claude, VS Code): nạp lại nếu bạn không đang gõ dở."""
        if e is None or self.entry is None or e.slug != self.entry.slug:
            self.set_entry(e)
            return
        self.entry = e
        if not self.dirty and self.editor.toPlainText() != e.notes():
            self._load_text()
            self.saved.setText("Đã nạp lại notes.md (vừa thay đổi bên ngoài)")
        self.refresh_list()

    def _load_text(self) -> None:
        self._loading = True
        self.editor.setPlainText(self.entry.notes() if self.entry else "")
        self._loading = False
        if self.btn_preview.isChecked():
            self._toggle_preview(True)

    # ---- ghi chú theo câu ----------------------------------------------------------------------
    def refresh_list(self) -> None:
        self.list.clear()
        items = session.note_list(self.entry) if self.entry is not None else []
        q = self.filter.text().strip().casefold()
        for it in items:
            if q and q not in (it["note"] + " " + it["text"]).casefold():
                continue
            s = it.get("srs")
            badge = f" · hộp {s['box']}" if s else ""
            w = QListWidgetItem(f"Câu {it['n']} ({it['id']}){badge} · {plain(it['text'], 90)}\n📝 {plain(it['note'], 220)}")
            w.setData(Qt.UserRole, it["id"])
            w.setToolTip(it["note"])
            self.list.addItem(w)
        self.empty.setVisible(not items)

    def _menu(self, pos) -> None:
        it = self.list.itemAt(pos)
        if not it:
            return
        qid = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Xem câu này", lambda: self.focus_question.emit(qid))
        m.addAction("Sửa ghi chú…", lambda: self.edit_note.emit(qid))
        m.addAction("Hỏi AI về câu này", lambda: self.ask_claude.emit(qid))
        m.addSeparator()
        m.addAction("Xoá ghi chú", lambda: self.delete_note.emit(qid))
        m.exec(self.list.mapToGlobal(pos))

    def export_md(self) -> None:
        if self.entry is None:
            return
        self.flush()
        path, _ = QFileDialog.getSaveFileName(self, "Xuất ghi chú ra file", f"{self.entry.slug}-ghi-chu.md",
                                              "Markdown (*.md)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(session.export_markdown(self.entry))
        self.saved.setText(f"Đã xuất: {path}")
