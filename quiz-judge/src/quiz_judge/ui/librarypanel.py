"""Cột trái: thư viện đề nhóm theo môn, ô tìm kiếm, nút soạn đề / nhập đề."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QHeaderView, QLabel, QLineEdit, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import library
from .responsive import FlowLayout

ROLE_SLUG = Qt.UserRole + 1


class LibraryPanel(QWidget):
    quiz_selected = Signal(str)
    compose_requested = Signal()
    import_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.entries: list[library.Entry] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 0, 8)
        lay.setSpacing(6)
        head = QLabel("Thư viện đề")
        head.setProperty("h", True)
        lay.addWidget(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm đề, môn, tag…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._fill())
        lay.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setIndentation(12)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tree.currentItemChanged.connect(self._changed)
        lay.addWidget(self.tree, 1)
        self.count = QLabel("")
        self.count.setProperty("muted", True)
        self.count.setMinimumWidth(1)           # đường dẫn thư viện dài không được ép cột phình ra
        lay.addWidget(self.count)
        row = FlowLayout()
        b1 = QPushButton("Soạn đề từ file…")
        b1.setToolTip("Claude chuyển một đề PDF/ảnh thành bài luyện có chấm tự động")
        b1.clicked.connect(self.compose_requested)
        b2 = QPushButton("Nhập GIFT/JSON…")
        b2.setToolTip("Nhập đề từ file Moodle GIFT, JSON hoặc quiz.toml (không cần Claude)")
        b2.clicked.connect(self.import_requested)
        row.addWidget(b1)
        row.addWidget(b2)
        lay.addLayout(row)
        self._silent = False

    def current_slug(self) -> str | None:
        it = self.tree.currentItem()
        return it.data(0, ROLE_SLUG) if it else None

    def reload(self, select: str | None = None) -> None:
        self.entries = library.list_all()
        self._fill(select or self.current_slug())

    def _match(self, e: library.Entry, q: str) -> bool:
        if not q:
            return True
        hay = " ".join([e.slug, e.title, e.subject, " ".join(map(str, e.raw.get("tags") or []))]).casefold()
        return all(w in hay for w in q.casefold().split())

    def _fill(self, select: str | None = None) -> None:
        select = select or self.current_slug()
        self._silent = True
        self.tree.clear()
        q = self.search.text().strip()
        groups: dict[str, QTreeWidgetItem] = {}
        bold = QFont()
        bold.setBold(True)
        target = None
        shown = 0
        total_due = 0
        for e in self.entries:
            if not self._match(e, q):
                continue
            subj = e.subject or "Khác"
            g = groups.get(subj)
            if g is None:
                g = QTreeWidgetItem([subj, ""])
                g.setFont(0, bold)
                g.setFlags(Qt.ItemIsEnabled)
                self.tree.addTopLevelItem(g)
                groups[subj] = g
            if e.quiz:
                st = library.stats(e)
                due = len(e.due())
                total_due += due
                right = f"⏰{due}" if due else (f"{st['best']:g}%" if st["best"] is not None else "")
                tip = f"{e.slug}\n{len(e.quiz.questions)} câu · đã làm {st['attempts']} lần"
                if st["best"] is not None:
                    tip += f" · tốt nhất {st['best']:g}%"
                if due:
                    tip += f"\n⏰ {due} câu đến hạn ôn hôm nay"
                npin = len(e.pinned())
                if npin:
                    tip += f"\n📌 {npin} câu đã ghim (F9 để xem)"
                keys = e.key_summary()
                if keys["claude"]:
                    tip += f"\n{keys['claude']} đáp án Claude giải, chưa xác nhận"
            else:
                right, tip = "lỗi", f"{e.slug}\n" + "\n".join(e.errors[:5])
            it = QTreeWidgetItem([e.title, right])
            it.setData(0, ROLE_SLUG, e.slug)
            it.setToolTip(0, tip)
            if not e.quiz:
                it.setForeground(1, QBrush(QColor("#cf222e")))
            g.addChild(it)
            shown += 1
            if e.slug == select:
                target = it
        self.tree.expandAll()
        text = f"{shown} đề" if self.entries else f"Thư viện trống: {library.library_root()}"
        if total_due:
            text += f" · ⏰ {total_due} câu đến hạn ôn hôm nay"
        self.count.setText(text)
        self.count.setToolTip(text)
        if target is not None:  # chỉ khôi phục vùng chọn, không phát quiz_selected (đề vẫn đang mở)
            self.tree.setCurrentItem(target)
        self._silent = False

    def select_first(self) -> None:
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            if g.childCount():
                self.tree.setCurrentItem(g.child(0))
                return

    def _changed(self, cur, _prev) -> None:
        if self._silent or cur is None:
            return
        slug = cur.data(0, ROLE_SLUG)
        if slug:
            self.quiz_selected.emit(slug)
