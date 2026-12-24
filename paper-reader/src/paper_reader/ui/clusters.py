"""Màn hình cụm bài toán: danh sách bài, bảng kết quả (dataset · metric · giá trị), bảng so sánh."""
from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QCompleter, QDialog, QDialogButtonBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QStyledItemDelegate,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from .responsive import FlowLayout

COLS = ["Bài báo", "Dataset", "Metric", "Giá trị", "Ghi chú", "Trang"]
FIELDS = [None, "dataset", "metric", "value", "note", "page"]


def _num(s: str) -> float | None:
    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", s or "")
    return float(m.group(0).replace(",", ".")) if m else None


class NumItem(QTableWidgetItem):
    """Sắp xếp theo số nếu ô là số, ngược lại theo chữ."""

    def __lt__(self, other):  # noqa: D105
        a, b = _num(self.text()), _num(other.text())
        if a is not None and b is not None:
            return a < b
        if a is None and b is not None:
            return False
        if a is not None and b is None:
            return True
        return self.text().lower() < other.text().lower()


class PaperDelegate(QStyledItemDelegate):
    def __init__(self, view: "ClusterView"):
        super().__init__(view)
        self.view = view

    def createEditor(self, parent, option, index):  # noqa: N802
        cb = QComboBox(parent)
        for p in self.view.paper_choices():
            cb.addItem(p["title"][:90] or f"#{p['id']}", p["id"])
        return cb

    def setEditorData(self, editor, index):  # noqa: N802
        pid = index.data(Qt.UserRole)
        i = editor.findData(pid)
        editor.setCurrentIndex(max(0, i))

    def setModelData(self, editor, model, index):  # noqa: N802
        model.setData(index, editor.currentData(), Qt.UserRole)
        model.setData(index, editor.currentText(), Qt.DisplayRole)


class CompleterDelegate(QStyledItemDelegate):
    def __init__(self, view: "ClusterView", column: str):
        super().__init__(view)
        self.view, self.column = view, column

    def createEditor(self, parent, option, index):  # noqa: N802
        e = QLineEdit(parent)
        c = QCompleter(self.view.db.distinct_values(self.view.cid, self.column), e)
        c.setCaseSensitivity(Qt.CaseInsensitive)
        c.setFilterMode(Qt.MatchContains)
        e.setCompleter(c)
        return e


class PickPapersDialog(QDialog):
    def __init__(self, db, exclude: set, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Thêm bài báo vào cụm")
        self.resize(520, 480)
        lay = QVBoxLayout(self)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Lọc…")
        lay.addWidget(self.q)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for p in db.papers():
            if p["id"] in exclude:
                continue
            it = QListWidgetItem(f"{p['title'] or '(không tiêu đề)'}\n{p['authors'][:80]} {p['year'] or ''}")
            it.setData(Qt.UserRole, p["id"])
            self.list.addItem(it)
        self.q.textChanged.connect(self._filter)
        lay.addWidget(self.list, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _filter(self, t):
        t = t.lower()
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setHidden(t not in it.text().lower())

    def selected(self) -> list[int]:
        return [it.data(Qt.UserRole) for it in self.list.selectedItems()]


class ClusterView(QWidget):
    openPaper = Signal(int, int)
    changed = Signal()

    def __init__(self, db, cid: int, parent=None):
        super().__init__(parent)
        self.db, self.cid = db, cid
        self._loading = False
        c = db.cluster(cid)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.name = QLineEdit(c["name"])
        self.name.setStyleSheet("font-size: 15pt; font-weight: 600; border: none; background: transparent;")
        self.name.editingFinished.connect(self._save_meta)
        self.desc = QLineEdit(c["description"])
        self.desc.setPlaceholderText("Mô tả ngắn về dạng bài toán (input → output, phạm vi…)")
        self.desc.editingFinished.connect(self._save_meta)
        lay.addWidget(self.name)
        lay.addWidget(self.desc)

        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)

        # --- bảng kết quả ---
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 8, 0, 0)
        bar = FlowLayout()
        self.f_ds = QComboBox()
        self.f_mt = QComboBox()
        for cb in (self.f_ds, self.f_mt):
            cb.currentIndexChanged.connect(self.load_results)
            cb.setMinimumWidth(110)
        bar.addWidget(QLabel("Dataset:"))
        bar.addWidget(self.f_ds)
        bar.addWidget(QLabel("Metric:"))
        bar.addWidget(self.f_mt)
        add = QPushButton("+ Thêm dòng")
        add.setProperty("primary", True)
        add.clicked.connect(self.add_row)
        rm = QPushButton("Xóa dòng")
        rm.clicked.connect(self.remove_rows)
        op = QPushButton("Mở trang")
        op.clicked.connect(self.open_selected)
        bar.addWidget(op)
        bar.addWidget(rm)
        bar.addWidget(add)
        v.addLayout(bar)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.horizontalHeader().setMinimumSectionSize(72)   # khung hẹp thì cuộn ngang, không bóp cột về 0
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setItemDelegateForColumn(0, PaperDelegate(self))
        self.table.setItemDelegateForColumn(1, CompleterDelegate(self, "dataset"))
        self.table.setItemDelegateForColumn(2, CompleterDelegate(self, "metric"))
        self.table.itemChanged.connect(self._cell_changed)
        self.table.cellDoubleClicked.connect(lambda r, c: c == 5 and self.open_selected())
        v.addWidget(self.table, 1)
        hint = QLabel("Mẹo: trong PDF, bôi đen con số → “+ Kết quả” để thêm nhanh kèm số trang. "
                      "Bấm tiêu đề cột để sắp xếp.")
        hint.setProperty("muted", True)
        hint.setWordWrap(True)
        v.addWidget(hint)
        self.tabs.addTab(w, "Bảng kết quả")

        # --- so sánh (pivot) ---
        self.pivot = QTableWidget()
        self.pivot.setSortingEnabled(True)
        self.pivot.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.pivot.verticalHeader().setVisible(False)
        self.pivot.cellDoubleClicked.connect(self._pivot_open)
        self.tabs.addTab(self.pivot, "So sánh")

        # --- bài báo ---
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 8, 0, 0)
        self.papers = QListWidget()
        self.papers.setWordWrap(True)
        self.papers.itemDoubleClicked.connect(lambda it: self.openPaper.emit(it.data(Qt.UserRole), -1))
        pv.addWidget(self.papers, 1)
        pb = QHBoxLayout()
        pb.addStretch()
        rmp = QPushButton("Bỏ khỏi cụm")
        rmp.clicked.connect(self.remove_papers)
        addp = QPushButton("+ Thêm bài từ thư viện")
        addp.setProperty("primary", True)
        addp.clicked.connect(self.add_papers)
        pb.addWidget(rmp)
        pb.addWidget(addp)
        pv.addLayout(pb)
        self.tabs.addTab(pw, "Bài báo")

        # --- ghi chú ---
        self.notes = QPlainTextEdit(c["notes"])
        self.notes.setPlaceholderText("Ghi chú chung cho cụm: hướng tiếp cận chính, baseline, lưu ý về setting…")
        self.notes.textChanged.connect(lambda: self.db.update_cluster(self.cid, notes=self.notes.toPlainText()))
        self.tabs.addTab(self.notes, "Ghi chú")

        self.reload()

    # ------------------------------------------------------------------
    def title(self) -> str:
        return self.name.text()

    def paper_choices(self) -> list[dict]:
        members = self.db.papers(self.cid)
        ids = {p["id"] for p in members}
        return members + [p for p in self.db.papers() if p["id"] not in ids]

    def reload(self):
        self._fill_filters()
        self.load_results()
        self.load_papers()

    def _fill_filters(self):
        for cb, col in ((self.f_ds, "dataset"), (self.f_mt, "metric")):
            cur = cb.currentText()
            cb.blockSignals(True)
            cb.clear()
            cb.addItem("Tất cả")
            cb.addItems(self.db.distinct_values(self.cid, col))
            i = cb.findText(cur)
            cb.setCurrentIndex(max(0, i))
            cb.blockSignals(False)

    def load_results(self):
        self._loading = True
        self.table.setSortingEnabled(False)
        rows = self.db.results(self.cid)
        ds = self.f_ds.currentText() if self.f_ds.currentIndex() > 0 else None
        mt = self.f_mt.currentText() if self.f_mt.currentIndex() > 0 else None
        rows = [r for r in rows if (not ds or r["dataset"] == ds) and (not mt or r["metric"] == mt)]
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            it = QTableWidgetItem(r["paper_title"] or "—")
            it.setData(Qt.UserRole, r["paper_id"])
            it.setData(Qt.UserRole + 1, r["id"])
            self.table.setItem(i, 0, it)
            for j, f in enumerate(FIELDS[1:], start=1):
                val = r[f]
                if f == "page":
                    val = "" if val is None else str(val + 1)
                cell = NumItem(str(val or ""))
                cell.setData(Qt.UserRole + 1, r["id"])
                self.table.setItem(i, j, cell)
        self.table.setSortingEnabled(True)
        self._loading = False
        self.load_pivot()

    def _cell_changed(self, it: QTableWidgetItem):
        if self._loading:
            return
        rid = it.data(Qt.UserRole + 1)
        if rid is None:
            return
        col = it.column()
        if col == 0:
            self.db.update_result(rid, paper_id=it.data(Qt.UserRole))
            if it.data(Qt.UserRole):
                self.db.set_paper_in_cluster(it.data(Qt.UserRole), self.cid, True)
                self.load_papers()
        elif FIELDS[col] == "page":
            n = _num(it.text())
            self.db.update_result(rid, page=int(n) - 1 if n else None)
        else:
            self.db.update_result(rid, **{FIELDS[col]: it.text().strip()})
            if FIELDS[col] in ("dataset", "metric"):
                self._fill_filters()
        self.load_pivot()
        self.changed.emit()

    def add_row(self):
        members = self.db.papers(self.cid)
        ds = self.f_ds.currentText() if self.f_ds.currentIndex() > 0 else ""
        mt = self.f_mt.currentText() if self.f_mt.currentIndex() > 0 else ""
        self.db.add_result(self.cid, members[0]["id"] if members else None, ds, mt)
        self.load_results()
        # focus the new row (highest id)
        for i in range(self.table.rowCount()):
            if self.table.item(i, 0).data(Qt.UserRole + 1) == max(
                    self.table.item(k, 0).data(Qt.UserRole + 1) for k in range(self.table.rowCount())):
                self.table.setCurrentCell(i, 0)
                self.table.editItem(self.table.item(i, 0))
                break

    def remove_rows(self):
        ids = {self.table.item(i.row(), 0).data(Qt.UserRole + 1) for i in self.table.selectedIndexes()}
        for rid in ids:
            self.db.delete_result(rid)
        self.reload()
        self.changed.emit()

    def open_selected(self):
        r = self.table.currentRow()
        if r < 0:
            return
        pid = self.table.item(r, 0).data(Qt.UserRole)
        n = _num(self.table.item(r, 5).text())
        if pid:
            self.openPaper.emit(pid, int(n) - 1 if n else -1)

    def load_pivot(self):
        rows = self.db.results(self.cid)
        cols = sorted({(r["dataset"], r["metric"]) for r in rows if r["dataset"] or r["metric"]},
                      key=lambda t: (t[0].lower(), t[1].lower()))
        papers: dict[int, str] = {}
        cells: dict[tuple, list[str]] = {}
        pages: dict[tuple, int] = {}
        for r in rows:
            if not r["paper_id"]:
                continue
            papers[r["paper_id"]] = r["paper_title"]
            key = (r["paper_id"], r["dataset"], r["metric"])
            if r["value"]:
                cells.setdefault(key, []).append(r["value"])
            if r["page"] is not None:
                pages[key] = r["page"]
        self.pivot.setSortingEnabled(False)
        self.pivot.clear()
        self.pivot.setColumnCount(1 + len(cols))
        self.pivot.setHorizontalHeaderLabels(["Bài báo"] + [f"{d}\n{m}" for d, m in cols])
        self.pivot.setRowCount(len(papers))
        for i, (pid, title) in enumerate(papers.items()):
            it = QTableWidgetItem(title)
            it.setData(Qt.UserRole, pid)
            self.pivot.setItem(i, 0, it)
            for j, (d, m) in enumerate(cols, start=1):
                vals = cells.get((pid, d, m), [])
                c = NumItem(" / ".join(vals))
                c.setData(Qt.UserRole, pid)
                c.setData(Qt.UserRole + 1, pages.get((pid, d, m), -1))
                c.setTextAlignment(Qt.AlignCenter)
                self.pivot.setItem(i, j, c)
        hh = self.pivot.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        for j in range(1, 1 + len(cols)):
            hh.setSectionResizeMode(j, QHeaderView.ResizeToContents)
        self.pivot.setSortingEnabled(True)

    def _pivot_open(self, r, c):
        it = self.pivot.item(r, c)
        if it and it.data(Qt.UserRole):
            pg = it.data(Qt.UserRole + 1)
            self.openPaper.emit(it.data(Qt.UserRole), pg if isinstance(pg, int) else -1)

    def load_papers(self):
        self.papers.clear()
        for p in self.db.papers(self.cid):
            it = QListWidgetItem(f"{p['title'] or '(không tiêu đề)'}\n{p['authors'][:100]} · {p['year'] or ''}"
                                 f"{' · ' + p['venue'] if p['venue'] else ''}")
            it.setData(Qt.UserRole, p["id"])
            self.papers.addItem(it)

    def add_papers(self):
        d = PickPapersDialog(self.db, {p["id"] for p in self.db.papers(self.cid)}, self)
        if d.exec():
            for pid in d.selected():
                self.db.set_paper_in_cluster(pid, self.cid, True)
            self.load_papers()
            self.changed.emit()

    def remove_papers(self):
        for it in self.papers.selectedItems():
            self.db.set_paper_in_cluster(it.data(Qt.UserRole), self.cid, False)
        self.load_papers()
        self.changed.emit()

    def _save_meta(self):
        name = self.name.text().strip()
        if not name:
            self.name.setText(self.db.cluster(self.cid)["name"])
            return
        try:
            self.db.update_cluster(self.cid, name=name, description=self.desc.text().strip())
        except Exception:  # noqa: BLE001 - tên trùng
            self.name.setText(self.db.cluster(self.cid)["name"])
        self.changed.emit()
