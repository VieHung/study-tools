"""Panel phải: kết quả chấm kiểu VNOJ + so sánh input / mong đợi / output của bạn."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
                               QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..judge import JudgeReport, TestVerdict
from ..problem import Problem
from .problemview import mono, read_preview

COLORS = {"AC": "#1a7f37", "WA": "#cf222e", "TLE": "#9a6700", "MLE": "#8250df", "RE": "#bc4c00",
          "CE": "#57606a", "NOTESTS": "#57606a", "CANCELLED": "#57606a", "…": "#57606a"}
SUMMARY = {"AC": "Accepted", "WA": "Wrong Answer", "TLE": "Time Limit Exceeded",
           "MLE": "Memory Limit Exceeded", "RE": "Runtime Error", "CE": "Compilation Error",
           "NOTESTS": "Chưa có test", "CANCELLED": "Đã hủy"}


class ResultsPanel(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.p: Problem | None = None
        self.outputs: dict[str, bytes] = {}
        self.rows: dict[str, TestVerdict] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.verdict = QLabel("Chưa chấm")
        self.verdict.setStyleSheet("font-size: 17pt; font-weight: 600;")
        self.summary = QLabel("Lưu file lời giải (Ctrl+S trong VS Code) để chấm.")
        self.summary.setProperty("muted", True)
        self.summary.setWordWrap(True)
        lay.addWidget(self.verdict)
        lay.addWidget(self.summary)
        sp = QSplitter(Qt.Vertical)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Test", "Kết quả", "Thời gian"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.currentCellChanged.connect(lambda r, *_: self._detail(r))
        sp.addWidget(self.table)
        det = QWidget()
        dl = QVBoxLayout(det)
        dl.setContentsMargins(0, 4, 0, 0)
        self.msg = QPlainTextEdit()
        self.msg.setReadOnly(True)
        self.msg.setMaximumHeight(90)
        self.msg.setFont(mono())
        dl.addWidget(self.msg)
        cols = QHBoxLayout()
        self.box = {}
        for key, label in (("in", "Input"), ("exp", "Mong đợi"), ("got", "Của bạn")):
            col = QVBoxLayout()
            lb = QLabel(label)
            lb.setProperty("muted", True)
            ed = QPlainTextEdit()
            ed.setReadOnly(True)
            ed.setFont(mono())
            ed.setLineWrapMode(QPlainTextEdit.NoWrap)
            col.addWidget(lb)
            col.addWidget(ed, 1)
            cols.addLayout(col, 1)
            self.box[key] = ed
        dl.addLayout(cols, 1)
        sp.addWidget(det)
        sp.setSizes([260, 300])
        lay.addWidget(sp, 1)

    # ---- trạng thái ---------------------------------------------------------
    def _set_verdict(self, v: str, text: str | None = None) -> None:
        self.verdict.setText(text or f"{v} · {SUMMARY.get(v, v)}")
        self.verdict.setStyleSheet(f"font-size: 17pt; font-weight: 600; color: {COLORS.get(v, '#57606a')};")

    def reset(self, p: Problem | None) -> None:
        self.p = p
        self.outputs = {}
        self.rows = {}
        self.table.setRowCount(0)
        self.msg.clear()
        for ed in self.box.values():
            ed.clear()
        self.verdict.setText("Chưa chấm")
        self.verdict.setStyleSheet("font-size: 17pt; font-weight: 600;")
        if p is not None:
            self.summary.setText(f"Đang theo dõi: {p.solution_path()}\nLưu file để chấm (hoặc F5).")

    def start(self, p: Problem) -> None:
        self.reset(p)
        self._set_verdict("…", "Đang chấm…")
        self.summary.setText(f"{p.solution_path().name} · {len(p.tests())} test")

    def add_test(self, v: TestVerdict) -> None:
        self.rows[v.name] = v
        r = self.table.rowCount()
        self.table.insertRow(r)
        name = QTableWidgetItem(("★ " if v.sample else "") + v.name)
        name.setData(Qt.UserRole, v.name)
        res = QTableWidgetItem(v.verdict)
        res.setForeground(QColor(COLORS.get(v.verdict, "#57606a")))
        f = res.font()
        f.setBold(True)
        res.setFont(f)
        tm = QTableWidgetItem(f"{v.time_ms} ms")
        tm.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for c, it in enumerate((name, res, tm)):
            self.table.setItem(r, c, it)

    def show_report(self, r: JudgeReport, outputs: dict[str, bytes] | None = None) -> None:
        if outputs is not None:
            self.outputs = outputs
        if self.table.rowCount() != len(r.tests):
            self.table.setRowCount(0)
            for t in r.tests:
                self.add_test(t)
        self._set_verdict(r.verdict)
        if r.verdict == "CE":
            self.summary.setText("Lỗi biên dịch:")
            self.msg.setPlainText(r.compile_log)
            self.msg.setMaximumHeight(16777215)
            return
        self.msg.setMaximumHeight(90)
        if r.verdict == "NOTESTS":
            self.summary.setText("Bài chưa có test. Dùng nút Sinh test (Claude) hoặc thêm vào thư mục tests/.")
            return
        ac = sum(t.verdict == "AC" for t in r.tests)
        mx = max((t.time_ms for t in r.tests), default=0)
        self.summary.setText(f"{ac}/{len(r.tests)} test AC · chậm nhất {mx} ms · tổng {r.total_ms} ms")
        first_bad = next((i for i, t in enumerate(r.tests) if t.verdict != "AC"), None)
        if first_bad is not None:
            self.table.setCurrentCell(first_bad, 0)

    def _detail(self, row: int) -> None:
        if row < 0 or self.p is None:
            return
        it = self.table.item(row, 0)
        if it is None:
            return
        name = it.data(Qt.UserRole)
        v = self.rows.get(name)
        case = next((c for c in self.p.tests() if c.name == name), None)
        self.msg.setPlainText(v.message if v else "")
        if case is None:
            return
        self.box["in"].setPlainText(read_preview(case.input))
        self.box["exp"].setPlainText(read_preview(case.output))
        got = self.outputs.get(name)
        self.box["got"].setPlainText(got.decode("utf-8", "replace") if got is not None else "")
