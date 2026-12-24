"""Giữa: các tab Đề / Lý thuyết / Test của bài đang mở."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter,
                               QTabWidget, QVBoxLayout, QWidget)

from ..problem import Problem
from .mdview import MarkdownView

PREVIEW_LIMIT = 64 << 10
LEVEL_TEXT = {
    "none": ("chưa kiểm chứng", "warn"), "samples": ("chỉ test mẫu", "warn"),
    "sol=samples": ("sol khớp test mẫu", "warn"), "sol=brute": ("sol khớp brute", "ok"),
    "user-ac": ("lời giải đã AC trên judge gốc", "ok"),
}


def mono() -> QFont:
    f = QFont("JetBrains Mono")
    f.setStyleHint(QFont.Monospace)
    f.setPointSize(10)
    return f


def read_preview(path) -> str:
    try:
        with open(path, "rb") as fh:
            data = fh.read(PREVIEW_LIMIT + 1)
    except OSError as e:
        return f"(không đọc được: {e})"
    text = data[:PREVIEW_LIMIT].decode("utf-8", "replace")
    return text + ("\n… (đã cắt, file dài hơn 64KB)" if len(data) > PREVIEW_LIMIT else "")


def level_text(p: Problem) -> tuple[str, str]:
    v = p.verified
    txt, cls = LEVEL_TEXT.get(v.get("level", "none"), (v.get("level", "?"), "warn"))
    if v.get("level") == "sol=brute":
        txt += f" ({v.get('rounds')} test)"
    return txt, cls


def statement_meta(p: Problem) -> dict:
    lv, cls = level_text(p)
    chips = [{"label": "Thời gian", "value": f"{p.time_limit_ms / 1000:g}s"},
             {"label": "Bộ nhớ", "value": f"{p.memory_mb}MB"},
             {"label": "Test", "value": str(len(p.tests()))},
             {"label": "Kiểm chứng", "value": lv, "cls": cls}]
    if p.url:
        chips.append({"label": "Nguồn", "value": p.source, "href": p.url})
    else:
        chips.append({"label": "Nguồn", "value": p.source})
    return {"title": p.title, "chips": chips}


class TestsTab(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.p: Problem | None = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        sp = QSplitter(Qt.Horizontal)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._show)
        sp.addWidget(self.list)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.inp, self.out = QPlainTextEdit(), QPlainTextEdit()
        for w, label in ((self.inp, "Input"), (self.out, "Output")):
            w.setReadOnly(True)
            w.setFont(mono())
            w.setLineWrapMode(QPlainTextEdit.NoWrap)
            lb = QLabel(label)
            lb.setProperty("muted", True)
            rl.addWidget(lb)
            rl.addWidget(w, 1)
        sp.addWidget(right)
        sp.setSizes([160, 600])
        lay.addWidget(sp)

    def set_problem(self, p: Problem | None) -> None:
        self.p = p
        self.list.clear()
        self.inp.clear()
        self.out.clear()
        if p is None:
            return
        for c in p.tests():
            it = QListWidgetItem(("★ " if c.sample else "") + c.name)
            it.setData(Qt.UserRole, c)
            self.list.addItem(it)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _show(self, cur, _prev) -> None:
        if cur is None:
            return
        c = cur.data(Qt.UserRole)
        self.inp.setPlainText(read_preview(c.input))
        self.out.setPlainText(read_preview(c.output))


class ProblemView(QTabWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.p: Problem | None = None
        self.statement = MarkdownView()
        self.theory = MarkdownView()
        self.tests_tab = TestsTab()
        self.addTab(self.statement, "Đề")
        self.addTab(self.theory, "Lý thuyết")
        self.addTab(self.tests_tab, "Test")

    def set_problem(self, p: Problem | None) -> None:
        self.p = p
        if p is None:
            self.statement.show_empty("Chọn một bài ở thư viện bên trái, hoặc bấm <b>Clone bài…</b>")
            self.theory.show_empty("")
            self.tests_tab.set_problem(None)
            return
        st = p.dir / "statement.md"
        md = st.read_text(encoding="utf-8") if st.is_file() else "*(chưa có đề — mở thư mục bài và ghi vào statement.md)*"
        if md.lstrip().startswith("# "):  # bỏ tiêu đề trùng với tiêu đề của trang
            first, _, rest = md.lstrip().partition("\n")
            if first[2:].strip() == p.title.strip():
                md = rest
        self.statement.show_doc(md, statement_meta(p))
        th = p.dir / "theory.md"
        if th.is_file():
            tmd = th.read_text(encoding="utf-8")
            if tmd.lstrip().startswith("# "):  # tiêu đề H1 của file trùng với tiêu đề trang
                tmd = tmd.lstrip().partition("\n")[2]
            self.theory.show_doc(tmd, {"title": f"Lý thuyết — {p.title}"})
        else:
            self.theory.show_empty("Chưa có lý thuyết cho bài này.<br>Bấm <b>Viết lý thuyết</b> để Claude "
                                   "soạn (ý tưởng, độ phức tạp, lỗi hay gặp, liên hệ slide môn học nếu có).")
        self.tests_tab.set_problem(p)

    def set_dark(self, dark: bool) -> None:
        self.statement.set_dark(dark)
        self.theory.set_dark(dark)
