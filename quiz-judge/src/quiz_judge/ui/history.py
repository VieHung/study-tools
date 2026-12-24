"""Tab “Lịch sử”: các lượt đã nộp của đề đang mở; nhấp đúp để xem lại."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLabel, QMenu, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..library import Entry

MODES = {"practice": "Luyện tập", "exam": "Thi thử", "retry": "Câu sai", "srs": "Ôn tập", "pinned": "Câu đã ghim"}


def _dur(sec: int) -> str:
    m, s = divmod(int(sec or 0), 60)
    return f"{m}:{s:02d}"


class HistoryPanel(QWidget):
    open_attempt = Signal(str)
    delete_attempt = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.summary = QLabel("")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Lúc", "Chế độ", "Điểm", "Thời gian"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        self.table.cellDoubleClicked.connect(lambda r, _c: self._open(r))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._menu)
        lay.addWidget(self.table, 1)
        hint = QLabel("Nhấp đúp một lượt để xem lại.")
        hint.setProperty("muted", True)
        lay.addWidget(hint)
        self.ids: list[str] = []

    def set_entry(self, e: Entry | None) -> None:
        self.table.setRowCount(0)
        self.ids = []
        if e is None or e.quiz is None:
            self.summary.setText("")
            return
        done = [a for a in e.attempts() if a.get("result")]
        done.reverse()
        if not done:
            self.summary.setText("Chưa có lượt nào. Bấm <b>Luyện tập</b> hoặc <b>Thi thử</b> để bắt đầu.")
        else:
            pcts = [a["result"]["percent"] for a in done]
            self.summary.setText(f"<b>{len(done)}</b> lượt · tốt nhất <b>{max(pcts):g}%</b> · "
                                 f"trung bình {sum(pcts) / len(pcts):.1f}%")
        for a in done:
            r = self.table.rowCount()
            self.table.insertRow(r)
            when = datetime.fromisoformat(a.get("finished") or a["started"]).strftime("%d/%m %H:%M")
            res = a["result"]
            pct = res["percent"]
            cells = [when, MODES.get(a["mode"], a["mode"]), f"{res['score']:g}/{res['max']:g} ({pct:g}%)",
                     _dur(a.get("duration_sec", 0)) + (" ⏱" if a.get("late") else "")]
            for c, t in enumerate(cells):
                it = QTableWidgetItem(t)
                if c == 2:
                    it.setForeground(QBrush(QColor("#1a7f37" if pct >= 80 else "#9a6700" if pct >= 50 else "#cf222e")))
                self.table.setItem(r, c, it)
            self.ids.append(a["id"])

    def _open(self, row: int) -> None:
        if 0 <= row < len(self.ids):
            self.open_attempt.emit(self.ids[row])

    def _menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        if row < 0:
            return
        m = QMenu(self)
        a1 = QAction("Xem lại", m)
        a1.triggered.connect(lambda: self._open(row))
        a2 = QAction("Xoá lượt này", m)
        a2.triggered.connect(lambda: self.delete_attempt.emit(self.ids[row]))
        m.addAction(a1)
        m.addAction(a2)
        m.exec(self.table.viewport().mapToGlobal(pos))
