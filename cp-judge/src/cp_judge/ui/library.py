"""Panel trái: thư viện bài (tìm kiếm, lọc tag/trạng thái), nút Clone / Bài dán tay."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout, QWidget)

from .. import problem
from ..problem import Problem

STATUS_ICON = {"ac": ("✓", "#1a7f37"), "tried": ("●", "#bf8700"), "todo": ("○", "#8c959f")}
STATUS_LABEL = {"": "Mọi trạng thái", "todo": "Chưa làm", "tried": "Đang làm", "ac": "Đã AC"}


class LibraryPanel(QWidget):
    problem_selected = Signal(str)
    clone_requested = Signal()
    paste_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.problems: list[Problem] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 4, 8)
        lay.setSpacing(6)
        head = QLabel("Thư viện bài")
        head.setProperty("h", True)
        lay.addWidget(head)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm theo tên, slug, tag…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._fill)
        lay.addWidget(self.search)
        row = QHBoxLayout()
        self.tag = QComboBox()
        self.tag.currentIndexChanged.connect(self._fill)
        self.status = QComboBox()
        for k, v in STATUS_LABEL.items():
            self.status.addItem(v, k)
        self.status.currentIndexChanged.connect(self._fill)
        row.addWidget(self.tag, 1)
        row.addWidget(self.status, 1)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._picked)
        lay.addWidget(self.list, 1)
        self.count = QLabel("")
        self.count.setProperty("muted", True)
        lay.addWidget(self.count)
        btns = QHBoxLayout()
        b1 = QPushButton("Clone bài…")
        b1.setProperty("primary", True)
        b1.setToolTip("Dán link VNOJ / Codeforces / AtCoder")
        b1.clicked.connect(self.clone_requested)
        b2 = QPushButton("Bài dán tay…")
        b2.setToolTip("Tạo bài trống để dán đề (HUSTack, đề trên giấy…)")
        b2.clicked.connect(self.paste_requested)
        btns.addWidget(b1)
        btns.addWidget(b2)
        lay.addLayout(btns)

    def reload(self, select: str | None = None) -> None:
        cur = select or self.current_slug()
        self.problems = problem.list_problems()
        tags = sorted({t for p in self.problems for t in p.tags})
        old = self.tag.currentData()
        self.tag.blockSignals(True)
        self.tag.clear()
        self.tag.addItem("Mọi chủ đề", "")
        for t in tags:
            self.tag.addItem(t, t)
        i = self.tag.findData(old)
        self.tag.setCurrentIndex(max(i, 0))
        self.tag.blockSignals(False)
        self._fill(select=cur)

    def current_slug(self) -> str | None:
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _fill(self, *_args, select: str | None = None) -> None:
        select = select or self.current_slug()
        q = self.search.text().strip().lower()
        tag, st = self.tag.currentData(), self.status.currentData()
        self.list.blockSignals(True)
        self.list.clear()
        shown = 0
        for p in self.problems:
            hay = " ".join([p.slug, p.title, *p.tags]).lower()
            if (q and q not in hay) or (tag and tag not in p.tags) or (st and p.status != st):
                continue
            icon, color = STATUS_ICON.get(p.status, STATUS_ICON["todo"])
            it = QListWidgetItem(f"{icon}  {p.title}\n     {p.slug}")
            it.setData(Qt.UserRole, p.slug)
            if p.status == "ac":
                it.setForeground(QColor(color))
            it.setToolTip(f"{p.title}\n{p.slug} · {p.source} · {', '.join(p.tags)}\n"
                          f"Kiểm chứng: {p.verified.get('level')}")
            self.list.addItem(it)
            shown += 1
            if p.slug == select:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)
        ac = sum(p.status == "ac" for p in self.problems)
        text = f"{shown}/{len(self.problems)} bài · {ac} đã AC"
        if problem.last_errors:
            text += f" · ⚠ {len(problem.last_errors)} bài lỗi"
        self.count.setText(text)
        self.count.setToolTip("\n".join(problem.last_errors))

    def _picked(self, cur, _prev) -> None:
        if cur is not None:
            self.problem_selected.emit(cur.data(Qt.UserRole))
