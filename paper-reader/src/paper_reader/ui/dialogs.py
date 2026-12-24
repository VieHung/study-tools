"""Hộp thoại: tải bài báo, sửa thông tin bài, thêm kết quả vào cụm, cài đặt."""
from __future__ import annotations

import re
from urllib.parse import quote

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QVBoxLayout)

from .. import fetcher, library
from .tasks import run_task


class FetchDialog(QDialog):
    """Nhập link arXiv / DOI / URL / tên bài → tìm và tải bản PDF công khai."""
    paperAdded = Signal(int)

    def __init__(self, db, parent=None, initial: str = ""):
        super().__init__(parent)
        self.db = db
        self.cands: list[fetcher.PaperMeta] = []
        self.busy = False
        self.setWindowTitle("Tải bài báo")
        self.resize(640, 460)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Dán link arXiv, mã DOI, URL trang bài báo, hoặc gõ tên bài:"))
        row = QHBoxLayout()
        self.input = QLineEdit(initial)
        self.input.setPlaceholderText("vd: 2106.09685 · 10.18653/v1/N19-1423 · Attention is all you need")
        self.input.returnPressed.connect(self.search)
        self.btn = QPushButton("Tìm")
        self.btn.setProperty("primary", True)
        self.btn.clicked.connect(self.search)
        row.addWidget(self.input, 1)
        row.addWidget(self.btn)
        lay.addLayout(row)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemDoubleClicked.connect(lambda _: self.download())
        lay.addWidget(self.list, 1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setProperty("muted", True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.status)
        row2 = QHBoxLayout()
        self.scholar = QPushButton("Tìm trên Google Scholar")
        self.scholar.clicked.connect(self.open_scholar)
        self.manual = QPushButton("Gắn file PDF đã có…")
        self.manual.setToolTip("Tự tải PDF bằng trình duyệt rồi gắn vào bài đang chọn")
        self.manual.clicked.connect(self.attach_manual)
        self.dl = QPushButton("Tải về và mở")
        self.dl.setProperty("primary", True)
        self.dl.clicked.connect(self.download)
        self.dl.setEnabled(False)
        row2.addWidget(self.scholar)
        row2.addWidget(self.manual)
        row2.addStretch()
        row2.addWidget(self.dl)
        lay.addLayout(row2)
        if initial:
            self.search()

    def _busy(self, on: bool, msg: str = ""):
        self.busy = on
        self.btn.setEnabled(not on)
        self.dl.setEnabled(not on and bool(self.cands))
        if msg:
            self.status.setText(msg)

    def search(self):
        q = self.input.text().strip()
        if not q or self.busy:
            return
        self.list.clear()
        self.cands = []
        self._busy(True, "Đang tìm…")
        run_task(lambda p: fetcher.resolve(q, p), on_progress=self.status.setText,
                 on_done=self._found, on_error=lambda e: self._busy(False, f"❌ {e}"))

    def _found(self, cands):
        self.cands = cands
        for m in cands:
            pdf = "✅ có PDF công khai" if m.pdf_urls else "⚠️ chưa thấy PDF công khai"
            it = QListWidgetItem(f"{m.label()}\n{pdf} · nguồn: {m.source}")
            self.list.addItem(it)
        if cands:
            self.list.setCurrentRow(0)
        self._busy(False, f"Tìm thấy {len(cands)} kết quả. Chọn một bài rồi bấm “Tải về và mở”.")

    def _current(self) -> fetcher.PaperMeta | None:
        r = self.list.currentRow()
        return self.cands[r] if 0 <= r < len(self.cands) else None

    def download(self):
        m = self._current()
        if not m or self.busy:
            return
        self._busy(True, "Đang tải…")
        run_task(lambda prog: library.fetch_into_library(self.db, m, prog), on_progress=self.status.setText,
                 on_done=self._downloaded, on_error=lambda e: self._busy(False, f"❌ {e}"))

    def _downloaded(self, pid: int):
        self._busy(False, "Xong.")
        self.paperAdded.emit(pid)
        self.accept()

    def open_scholar(self):
        m = self._current()
        q = m.title if m and m.title else self.input.text().strip()
        QDesktopServices.openUrl(QUrl(f"https://scholar.google.com/scholar?q={quote(q)}"))

    def attach_manual(self):
        path, _ = QFileDialog.getOpenFileName(self, "Chọn file PDF", "", "PDF (*.pdf)")
        if not path or self.busy:
            return
        m = self._current()

        def work(prog):
            pid = library.import_local(self.db, path, prog)
            if m:
                self.db.update_paper(pid, **{k: v for k, v in dict(
                    title=m.title, authors=m.authors_str, year=m.year, venue=m.venue, doi=m.doi,
                    arxiv_id=m.arxiv_id, abstract=m.abstract, url=m.url).items() if v})
            return pid

        self._busy(True, "Đang nhập file…")
        run_task(work, on_progress=self.status.setText, on_done=self._downloaded,
                 on_error=lambda e: self._busy(False, f"❌ {e}"))


class PaperInfoDialog(QDialog):
    def __init__(self, db, paper: dict, parent=None):
        super().__init__(parent)
        self.db, self.paper = db, paper
        self.setWindowTitle("Thông tin bài báo")
        self.resize(560, 520)
        form = QFormLayout(self)
        self.f = {}
        for key, label in [("title", "Tiêu đề"), ("authors", "Tác giả"), ("year", "Năm"),
                           ("venue", "Hội nghị/Tạp chí"), ("doi", "DOI"), ("arxiv_id", "arXiv"),
                           ("url", "URL")]:
            w = QLineEdit(str(paper.get(key) or ""))
            self.f[key] = w
            form.addRow(label, w)
        self.abs = QPlainTextEdit(paper.get("abstract") or "")
        form.addRow("Tóm tắt", self.abs)
        self.clusters: list[tuple[int, QCheckBox]] = []
        member = set(db.paper_clusters(paper["id"]))
        cl = db.clusters()
        if cl:
            box = QVBoxLayout()
            for c in cl:
                cb = QCheckBox(c["name"])
                cb.setChecked(c["id"] in member)
                self.clusters.append((c["id"], cb))
                box.addWidget(cb)
            form.addRow("Cụm bài toán", box)
        form.addRow(QLabel(f"File: {paper['pdf_path']}"))
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def save(self):
        vals = {k: w.text().strip() for k, w in self.f.items()}
        y = vals.get("year", "")
        vals["year"] = int(y) if re.fullmatch(r"\d{4}", y) else None
        vals["abstract"] = self.abs.toPlainText().strip()
        self.db.update_paper(self.paper["id"], **vals)
        for cid, cb in self.clusters:
            self.db.set_paper_in_cluster(self.paper["id"], cid, cb.isChecked())
        self.accept()


class AddResultDialog(QDialog):
    """Thêm một dòng (dataset, metric, giá trị) vào bảng kết quả của cụm bài toán."""

    def __init__(self, db, paper: dict, page: int, text: str, parent=None):
        super().__init__(parent)
        self.db, self.paper, self.page = db, paper, page
        self.setWindowTitle("Thêm vào bảng kết quả")
        self.resize(460, 300)
        form = QFormLayout(self)
        form.addRow(QLabel(f"<b>{paper['title'][:90]}</b> — trang {page + 1}"))
        self.cluster = QComboBox()
        self.cluster.setEditable(True)
        self.cluster.setInsertPolicy(QComboBox.NoInsert)
        member = db.paper_clusters(paper["id"])
        clusters = db.clusters()
        clusters.sort(key=lambda c: (c["id"] not in member, c["name"].lower()))
        for c in clusters:
            self.cluster.addItem(c["name"], c["id"])
        self.cluster.lineEdit().setPlaceholderText("Chọn hoặc gõ tên cụm mới")
        self.cluster.currentIndexChanged.connect(self._update_completers)
        form.addRow("Cụm bài toán", self.cluster)
        self.dataset = QLineEdit()
        self.metric = QLineEdit()
        num = re.search(r"[-+]?\d+(?:[.,]\d+)?\s*%?", text)
        self.value = QLineEdit(num.group(0).strip() if num and len(text) < 40 else "")
        self.note = QLineEdit("" if num and len(text) < 40 else text[:200])
        form.addRow("Dataset", self.dataset)
        form.addRow("Metric", self.metric)
        form.addRow("Giá trị", self.value)
        form.addRow("Ghi chú", self.note)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self._update_completers()

    def _update_completers(self):
        cid = self.cluster.currentData()
        if cid:
            for w, col in ((self.dataset, "dataset"), (self.metric, "metric")):
                c = QCompleter(self.db.distinct_values(cid, col), w)
                c.setCaseSensitivity(Qt.CaseInsensitive)
                c.setFilterMode(Qt.MatchContains)
                w.setCompleter(c)

    def save(self):
        name = self.cluster.currentText().strip()
        if not name:
            self.cluster.setFocus()
            return
        cid = self.cluster.currentData()
        if not cid or self.cluster.itemText(self.cluster.currentIndex()) != name:
            existing = next((c for c in self.db.clusters() if c["name"].lower() == name.lower()), None)
            cid = existing["id"] if existing else self.db.add_cluster(name)
        self.db.add_result(cid, self.paper["id"], self.dataset.text().strip(), self.metric.text().strip(),
                           self.value.text().strip(), self.note.text().strip(), self.page)
        self.cluster_id = cid
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.s = settings
        self.setWindowTitle("Cài đặt")
        form = QFormLayout(self)
        self.theme = QComboBox()
        for k, v in [("system", "Theo hệ thống"), ("light", "Sáng"), ("dark", "Tối")]:
            self.theme.addItem(v, k)
        self.theme.setCurrentIndex(["system", "light", "dark"].index(settings.theme))
        form.addRow("Giao diện", self.theme)
        self.invert = QCheckBox("Đảo màu trang PDF khi dùng giao diện tối")
        self.invert.setChecked(settings.invert_pdf_in_dark)
        form.addRow("", self.invert)
        self.tr = QComboBox()
        for k, v in [("google", "Google Translate (miễn phí)"), ("mymemory", "MyMemory (miễn phí, giới hạn/ngày)"),
                     ("off", "Tắt")]:
            self.tr.addItem(v, k)
        idx = self.tr.findData(settings.translator)
        self.tr.setCurrentIndex(max(0, idx))
        form.addRow("Máy dịch", self.tr)
        self.claude = QLineEdit(settings.claude_cmd)
        form.addRow("Lệnh Claude CLI", self.claude)
        from ..config import data_dir
        lb = QLabel(f"Dữ liệu: {data_dir()}")
        lb.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lb.setProperty("muted", True)
        form.addRow(lb)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        form.addRow(bb)

    def save(self):
        self.s.theme = self.theme.currentData()
        self.s.invert_pdf_in_dark = self.invert.isChecked()
        self.s.translator = self.tr.currentData()
        self.s.claude_cmd = self.claude.text().strip() or "claude"
        self.s.save()
        self.accept()

