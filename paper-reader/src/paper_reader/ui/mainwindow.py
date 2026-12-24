"""Cửa sổ chính: thư viện (trái) · tab PDF / cụm bài toán (giữa) · công cụ đọc (phải)."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDockWidget, QFileDialog, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow,
                               QMenu, QMessageBox, QPushButton, QSizePolicy, QSpinBox, QStackedWidget, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from .. import library
from ..config import APP_NAME
from ..db import now
from .clusters import ClusterView
from .dialogs import AddResultDialog, FetchDialog, PaperInfoDialog, SettingsDialog
from .chat import AskPanel
from .panels import GlossaryPanel, NotesPanel, TermPanel
from .pdfview import PdfView
from .responsive import SidePanels, ToolbarOverflow, fit_side_widths, resize_to_screen, valid_widths
from .tasks import run_task
from .theme import apply_theme, resolve_dark


# ===========================================================================
class LibraryPanel(QWidget):
    def __init__(self, win: "MainWindow"):
        super().__init__()
        self.win, self.db = win, win.db
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        # bài báo
        pw = QWidget()
        pv = QVBoxLayout(pw)
        pv.setContentsMargins(0, 6, 0, 0)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Tìm theo tiêu đề, tác giả, ghi chú…")
        self.q.textChanged.connect(self.refresh_papers)
        self.cf = QComboBox()
        self.cf.currentIndexChanged.connect(self.refresh_papers)
        self.show_auto = QCheckBox("Hiện cả bài tự tải từ trích dẫn")
        self.show_auto.setChecked(True)
        self.show_auto.toggled.connect(self.refresh_papers)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.itemActivated.connect(lambda it: win.open_paper(it.data(Qt.UserRole)))
        self.list.itemClicked.connect(lambda it: win.open_paper(it.data(Qt.UserRole)))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._paper_menu)
        pv.addWidget(self.q)
        pv.addWidget(self.cf)
        pv.addWidget(self.list, 1)
        pv.addWidget(self.show_auto)
        self.tabs.addTab(pw, "Bài báo")

        # cụm bài toán
        cw = QWidget()
        cv = QVBoxLayout(cw)
        cv.setContentsMargins(0, 6, 0, 0)
        self.clist = QListWidget()
        self.clist.setWordWrap(True)
        self.clist.setResizeMode(QListView.Adjust)
        self.clist.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.clist.itemActivated.connect(lambda it: win.open_cluster(it.data(Qt.UserRole)))
        self.clist.itemClicked.connect(lambda it: win.open_cluster(it.data(Qt.UserRole)))
        self.clist.setContextMenuPolicy(Qt.CustomContextMenu)
        self.clist.customContextMenuRequested.connect(self._cluster_menu)
        cv.addWidget(self.clist, 1)
        add = QPushButton("+ Cụm bài toán mới")
        add.setProperty("primary", True)
        add.clicked.connect(self.new_cluster)
        cv.addWidget(add)
        self.tabs.addTab(cw, "Cụm bài toán")
        self.refresh()

    def refresh(self):
        self.refresh_clusters()
        self.refresh_papers()

    def refresh_clusters(self):
        cur = self.cf.currentData()
        self.cf.blockSignals(True)
        self.cf.clear()
        self.cf.addItem("Tất cả bài báo", None)
        self.cf.addItem("★ Đã gắn sao", "starred")
        self.clist.clear()
        for c in self.db.clusters():
            self.cf.addItem(f"{c['name']} ({c['n']})", c["id"])
            it = QListWidgetItem(f"{c['name']}  ·  {c['n']} bài" +
                                 (f"\n{c['description']}" if c["description"] else ""))
            it.setData(Qt.UserRole, c["id"])
            self.clist.addItem(it)
        i = self.cf.findData(cur)
        self.cf.setCurrentIndex(max(0, i))
        self.cf.blockSignals(False)

    def refresh_papers(self):
        q = self.q.text().lower().strip()
        sel = self.list.currentItem().data(Qt.UserRole) if self.list.currentItem() else None
        self.list.clear()
        f = self.cf.currentData()
        rows = self.db.papers(starred=True) if f == "starred" else self.db.papers(f)
        for p in rows:
            if p["auto_added"] and not self.show_auto.isChecked():
                continue
            hay = f"{p['title']} {p['authors']} {p['venue']} {p['year']} {p.get('notes', '')}".lower()
            if q and q not in hay:
                continue
            au = p["authors"].split(",")[0] + (" et al." if "," in p["authors"] else "")
            meta = " · ".join(x for x in (au, str(p["year"] or ""), p["venue"][:30]) if x.strip())
            prefix = ("★ " if p["starred"] else "") + ("↳ " if p["auto_added"] else "")
            it = QListWidgetItem(f"{prefix}{p['title'] or Path(p['pdf_path']).name}\n{meta}")
            it.setData(Qt.UserRole, p["id"])
            if p["auto_added"]:
                it.setToolTip("Tự động tải về khi tra thuật ngữ (bài được trích dẫn)")
            self.list.addItem(it)
            if p["id"] == sel:
                self.list.setCurrentItem(it)

    def new_cluster(self):
        name, ok = QInputDialog.getText(self, "Cụm bài toán mới", "Tên cụm (vd: Vietnamese ASR, RAG, …):")
        if ok and name.strip():
            try:
                cid = self.db.add_cluster(name.strip())
            except Exception:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, "Tên cụm đã tồn tại.")
                return
            self.refresh()
            self.win.open_cluster(cid)

    def _cluster_menu(self, pos):
        it = self.clist.itemAt(pos)
        if not it:
            return
        cid = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Mở", lambda: self.win.open_cluster(cid))
        m.addAction("Xóa cụm", lambda: self._delete_cluster(cid))
        m.exec(self.clist.mapToGlobal(pos))

    def _delete_cluster(self, cid):
        c = self.db.cluster(cid)
        if QMessageBox.question(self, APP_NAME, f"Xóa cụm “{c['name']}” và bảng kết quả của nó?\n"
                                "(Các bài báo vẫn giữ trong thư viện.)") == QMessageBox.Yes:
            self.win.close_cluster_tab(cid)
            self.db.delete_cluster(cid)
            self.refresh()

    def _paper_menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            return
        pid = it.data(Qt.UserRole)
        p = self.db.paper(pid)
        m = QMenu(self)
        m.addAction("Mở", lambda: self.win.open_paper(pid))
        m.addAction("Bỏ sao" if p["starred"] else "★ Gắn sao (đáng đọc lại)",
                    lambda: self.win.set_starred(pid, not p["starred"]))
        m.addAction("Sửa thông tin…", lambda: self.win.edit_paper(pid))
        sub = m.addMenu("Cụm bài toán")
        member = set(self.db.paper_clusters(pid))
        for c in self.db.clusters():
            a = sub.addAction(c["name"])
            a.setCheckable(True)
            a.setChecked(c["id"] in member)
            a.toggled.connect(lambda on, cid=c["id"]: (self.db.set_paper_in_cluster(pid, cid, on),
                                                       self.win.refresh_all()))
        sub.addSeparator()
        sub.addAction("Cụm mới…", lambda: self._new_cluster_with(pid))
        m.addSeparator()
        if p["url"]:
            m.addAction("Mở trang web của bài", lambda: QDesktopServices.openUrl(QUrl(p["url"])))
        m.addAction("Mở thư mục chứa file",
                    lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p["pdf_path"]).parent))))
        m.addSeparator()
        m.addAction("Xóa khỏi thư viện…", lambda: self._delete_paper(pid))
        m.exec(self.list.mapToGlobal(pos))

    def _new_cluster_with(self, pid):
        name, ok = QInputDialog.getText(self, "Cụm bài toán mới", "Tên cụm:")
        if ok and name.strip():
            try:
                cid = self.db.add_cluster(name.strip())
            except Exception:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, "Tên cụm đã tồn tại.")
                return
            self.db.set_paper_in_cluster(pid, cid, True)
            self.win.refresh_all()

    def _delete_paper(self, pid):
        p = self.db.paper(pid)
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setText(f"Xóa “{p['title'][:80]}” khỏi thư viện?\nHighlight, ghi chú và các dòng kết quả của bài "
                    "cũng bị xóa.")
        del_file = box.addButton("Xóa cả file PDF", QMessageBox.DestructiveRole)
        keep = box.addButton("Chỉ xóa khỏi thư viện", QMessageBox.AcceptRole)
        box.addButton("Hủy", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() not in (del_file, keep):
            return
        self.win.close_paper_tab(pid)
        self.db.delete_paper(pid)
        if box.clickedButton() is del_file:
            try:
                os.remove(p["pdf_path"])
            except OSError:
                pass
        self.win.refresh_all()


# ===========================================================================
class Welcome(QWidget):
    def __init__(self, win):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.addStretch()
        t = QLabel("<h2>Paper Reader</h2>"
                   "<p>Mở một bài báo từ thư viện bên trái, hoặc:</p>")
        t.setAlignment(Qt.AlignCenter)
        t.setWordWrap(True)
        lay.addWidget(t)
        row = QVBoxLayout()
        b1 = QPushButton("Tải bài báo (arXiv / DOI / tên bài)…")
        b1.setProperty("primary", True)
        b1.clicked.connect(win.fetch_dialog)
        b2 = QPushButton("Mở file PDF trên máy…")
        b2.clicked.connect(win.open_file)
        for b in (b1, b2):
            b.setMaximumWidth(340)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            hb = QHBoxLayout()   # giữ nút ở giữa, tối đa 340px
            hb.addStretch(1)
            hb.addWidget(b, 100)
            hb.addStretch(1)
            row.addLayout(hb)
        lay.addLayout(row)
        tips = QLabel("Kéo-thả file PDF vào cửa sổ để thêm vào thư viện.\n"
                      "Trong PDF: bôi đen chữ → tô màu (H), ghi chú (N), dịch (T), tra thuật ngữ (E).\n"
                      "Ctrl+cuộn chuột để phóng to/thu nhỏ · Ctrl+F tìm trong bài · Alt+← quay lại sau khi bấm link.")
        tips.setAlignment(Qt.AlignCenter)
        tips.setWordWrap(True)
        tips.setProperty("muted", True)
        lay.addSpacing(16)
        lay.addWidget(tips)
        lay.addStretch()


class SearchBar(QWidget):
    def __init__(self, win):
        super().__init__()
        self.win = win
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Tìm trong bài…")
        self.q.returnPressed.connect(self.go)
        self.count = QLabel("")
        self.count.setProperty("muted", True)
        prev = QToolButton()
        prev.setText("▲")
        prev.clicked.connect(lambda: self.step(-1))
        nxt = QToolButton()
        nxt.setText("▼")
        nxt.clicked.connect(lambda: self.step(1))
        close = QToolButton()
        close.setText("✕")
        close.clicked.connect(self.close_bar)
        lay.addWidget(self.q, 1)
        lay.addWidget(self.count)
        lay.addWidget(prev)
        lay.addWidget(nxt)
        lay.addWidget(close)
        self._last = ""
        esc = QShortcut(QKeySequence("Esc"), self)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        esc.activated.connect(self.close_bar)
        self.hide()

    def open(self):
        self.show()
        self.q.setFocus()
        self.q.selectAll()

    def go(self):
        v = self.win.current_view()
        if not v:
            return
        t = self.q.text()
        if t != self._last:
            self._last = t
            n = v.search(t)
            self.count.setText(f"{n} kết quả" if n else "Không thấy")
        else:
            self.step(1)

    def step(self, d):
        v = self.win.current_view()
        if v:
            i, n = v.search_step(d)
            if n:
                self.count.setText(f"{i}/{n}")

    def close_bar(self):
        v = self.win.current_view()
        if v:
            v.search("")
        self._last = ""
        self.hide()


# ===========================================================================
class MainWindow(QMainWindow):
    def __init__(self, db, settings):
        super().__init__()
        self.db, self.settings = db, settings
        self.dark = resolve_dark(settings.theme)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(420, 360)
        resize_to_screen(self, 1500, 920)
        self.setAcceptDrops(True)
        self.setDockOptions(QMainWindow.AnimatedDocks | QMainWindow.AllowTabbedDocks)

        # center
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._tab_changed)
        self.search_bar = SearchBar(self)
        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        cv.addWidget(self.search_bar)
        self.stack = QStackedWidget()
        self.welcome = Welcome(self)
        self.stack.addWidget(self.welcome)
        self.stack.addWidget(self.tabs)
        cv.addWidget(self.stack, 1)
        self.setCentralWidget(center)

        # left dock
        self.library = LibraryPanel(self)
        self.left = QDockWidget("Thư viện", self)
        self.left.setObjectName("library")
        self.left.setWidget(self.library)
        self.left.setFeatures(QDockWidget.DockWidgetClosable)
        self.left.setTitleBarWidget(QWidget())
        self.addDockWidget(Qt.LeftDockWidgetArea, self.left)

        # right dock
        self.term_panel = TermPanel(db, settings)
        self.notes_panel = NotesPanel(db)
        self.ask_panel = AskPanel(db, settings)
        self.gloss_panel = GlossaryPanel(db)
        self.side = QTabWidget()
        self.side.setUsesScrollButtons(False)   # đủ 4 tab ở mọi độ rộng: chật thì rút gọn chữ
        self.side.setElideMode(Qt.ElideRight)
        self.side.addTab(self.term_panel, "Tra && Dịch")
        self.side.addTab(self.notes_panel, "Ghi chú")
        self.side.addTab(self.gloss_panel, "Sổ từ")
        self.side.setTabToolTip(2, "Sổ thuật ngữ")
        self.side.addTab(self.ask_panel, "Hỏi AI")
        self.side.setMinimumWidth(280)
        self.right = QDockWidget("Công cụ", self)
        self.right.setObjectName("tools")
        self.right.setWidget(self.side)
        self.right.setFeatures(QDockWidget.DockWidgetClosable)
        self.right.setTitleBarWidget(QWidget())
        self.addDockWidget(Qt.RightDockWidgetArea, self.right)
        self.resizeDocks([self.left, self.right], [300, 400], Qt.Horizontal)

        self.term_panel.openPaper.connect(lambda pid, pg, term: self.open_paper(pid, pg, term))
        self.term_panel.glossaryChanged.connect(self.gloss_panel.refresh)
        self.term_panel.glossaryChanged.connect(self.library.refresh_papers)
        self.gloss_panel.openPaper.connect(lambda pid, pg, term: self.open_paper(pid, pg, term))
        self.notes_panel.jump.connect(self._jump_to_highlight)
        self.notes_panel.edit.connect(self._edit_highlight)
        self.notes_panel.removed.connect(lambda _: self._reload_highlights())

        self.docks = {0: self.left, 1: self.right}
        self.panels = SidePanels(self, lambda i: not self.docks[i].isHidden(), self._set_dock,
                                 [0, 1], wide=1060, mid=720)
        self._dock_w = dict(enumerate(valid_widths(settings.side_widths)))     # độ rộng người dùng muốn
        self._last_w, self._fitting = 0, False
        for d in self.docks.values():
            d.installEventFilter(self)
        self.ask_panel.set_dark(self.dark)
        self._build_toolbar()
        self.statusBar().showMessage("Sẵn sàng")
        self._restore_layout()
        self._update_controls()

    # ---- toolbar ---------------------------------------------------------
    def _act(self, text, fn, shortcut=None, tip=None):
        a = QAction(text, self)
        a.triggered.connect(fn)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        a.setToolTip(f"{tip or text}" + (f" ({QKeySequence(shortcut).toString()})" if shortcut else ""))
        self.addAction(a)
        return a

    def _build_toolbar(self):
        tb = self.addToolBar("Chính")
        tb.setObjectName("main-toolbar")
        tb.setMovable(False)
        tb.setIconSize(QSize(16, 16))
        self.a_left = self.left.toggleViewAction()
        self.a_left.setText("◧ Thư viện")
        self.a_left.setShortcut(QKeySequence("Ctrl+B"))
        self.a_left.setToolTip("Ẩn/hiện thư viện (Ctrl+B)")
        self.a_left.triggered.connect(lambda _on: self._dock_toggled(0))
        tb.addAction(self.a_left)
        tb.addSeparator()
        a_open = self._act("Mở PDF", self.open_file, "Ctrl+O", "Mở file PDF trên máy")
        a_fetch = self._act("Tải bài báo", self.fetch_dialog, "Ctrl+N", "Tải bài từ arXiv / DOI / tên bài")
        tb.addAction(a_open)
        tb.addAction(a_fetch)
        tb.addSeparator()
        self.a_zoom_out = self._act("−", lambda: self._view_call("zoom_out"), "Ctrl+-", "Thu nhỏ")
        self.a_zoom_in = self._act("+", lambda: self._view_call("zoom_in"), "Ctrl+=", "Phóng to")
        self.a_fit = self._act("Vừa khung", lambda: self._view_call("fit_width"), "Ctrl+0", "Vừa chiều rộng")
        self._act("", lambda: self._view_call("zoom_in"), "Ctrl++")
        tb.addAction(self.a_zoom_out)
        self.zoom_label = QLabel("100%")
        self.zoom_label.setMinimumWidth(44)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        w_zoom = tb.addWidget(self.zoom_label)
        tb.addAction(self.a_zoom_in)
        tb.addAction(self.a_fit)
        tb.addSeparator()
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setKeyboardTracking(False)
        self.page_spin.setButtonSymbols(QSpinBox.NoButtons)
        self.page_spin.setAlignment(Qt.AlignCenter)
        self.page_spin.setFixedWidth(52)
        self.page_spin.valueChanged.connect(lambda v: self.current_view() and
                                            self.current_view().current_page() != v - 1 and
                                            self.current_view().goto(v - 1))
        self.page_total = QLabel("/ 0")
        w_page = tb.addWidget(QLabel(" Trang "))
        tb.addWidget(self.page_spin)
        tb.addWidget(self.page_total)
        tb.addSeparator()
        self.a_search = self._act("Tìm", self.search_bar.open, "Ctrl+F", "Tìm trong bài")
        tb.addAction(self.a_search)
        self.a_info = self._act("Thông tin bài", lambda: self.current_view() and
                                self.edit_paper(self.current_view().paper["id"]), None,
                                "Sửa thông tin & gán cụm bài toán")
        tb.addAction(self.a_info)
        self.a_star = self._act("☆ Gắn sao", lambda on: self.current_view() and
                                self.set_starred(self.current_view().paper["id"], on), "Ctrl+D",
                                "Gắn sao: bài hay, nên đọc lại")
        self.a_star.setCheckable(True)
        tb.addAction(self.a_star)
        self.a_export = self._act("Xuất PDF", self.export_pdf, None, "Xuất bản PDF có highlight + ghi chú")
        tb.addAction(self.a_export)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        w_spacer = tb.addWidget(spacer)
        self.a_theme = self._act("🌙" if not self.dark else "☀", self.toggle_theme, "Ctrl+Shift+L",
                                 "Đổi giao diện sáng/tối")
        tb.addAction(self.a_theme)
        a_settings = self._act("Cài đặt", self.settings_dialog, "Ctrl+,")
        tb.addAction(a_settings)
        tb.addSeparator()
        self.a_right = self.right.toggleViewAction()
        self.a_right.setText("Công cụ ◨")
        self.a_right.setShortcut(QKeySequence("Ctrl+J"))
        self.a_right.setToolTip("Ẩn/hiện bảng công cụ: dịch, ghi chú, sổ thuật ngữ, hỏi AI (Ctrl+J)")
        self.a_right.triggered.connect(lambda _on: self._dock_toggled(1))
        tb.addAction(self.a_right)
        # số nhỏ = bị dồn vào “⋯” trước; hai nút ẩn/hiện cột và ô số trang luôn hiện
        self.overflow = ToolbarOverflow(tb, [
            (self.a_export, 1, None), (self.a_info, 2, None), (w_page, 3, False), (a_settings, 4, None),
            (self.a_theme, 5, None), (w_zoom, 6, False), (self.a_star, 7, None), (self.a_fit, 8, None),
            (a_open, 9, None), (self.a_search, 10, None), (self.a_zoom_out, 11, None), (self.a_zoom_in, 11, None),
            (a_fetch, 13, None)], before=w_spacer)
        self._act("", lambda: self.tabs.currentIndex() >= 0 and self.close_tab(self.tabs.currentIndex()),
                  "Ctrl+W")

    def _view_call(self, name):
        v = self.current_view()
        if v:
            getattr(v, name)()

    # ---- tabs ------------------------------------------------------------
    def current_view(self) -> PdfView | None:
        w = self.tabs.currentWidget()
        return w if isinstance(w, PdfView) else None

    def _find_tab(self, pred):
        for i in range(self.tabs.count()):
            if pred(self.tabs.widget(i)):
                return i
        return -1

    def open_paper(self, pid: int, page: int = -1, term: str | None = None):
        i = self._find_tab(lambda w: isinstance(w, PdfView) and w.paper["id"] == pid)
        if i < 0:
            p = self.db.paper(pid)
            if not p:
                return
            if not p["pdf_path"] or not Path(p["pdf_path"]).exists():
                QMessageBox.warning(self, APP_NAME, f"Không tìm thấy file PDF:\n{p['pdf_path']}")
                return
            try:
                v = PdfView(p, self.db, self.settings, self.dark)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, f"Không mở được PDF: {e}")
                return
            v.pageChanged.connect(self._page_changed)
            v.zoomChanged.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))
            v.translateRequested.connect(self._translate)
            v.lookupRequested.connect(lambda pg, rects, text, v=v: self._lookup(v, pg, rects, text))
            v.askRequested.connect(self._ask)
            v.addResultRequested.connect(lambda pg, text, v=v: self._add_result(v, pg, text))
            v.highlightsChanged.connect(self.notes_panel.refresh)
            title = p["title"] or Path(p["pdf_path"]).stem
            i = self.tabs.addTab(v, title[:28] + ("…" if len(title) > 28 else ""))
            self.tabs.setTabToolTip(i, title)
            self.db.update_paper(pid, last_opened=now())
            QTimer.singleShot(50, self.library.refresh_papers)
        self.tabs.setCurrentIndex(i)
        v = self.tabs.widget(i)
        if page is not None and page >= 0:
            if term:
                QTimer.singleShot(80, lambda: v.show_term(page, term))
            else:
                QTimer.singleShot(80, lambda: v.goto(page, remember=True))
        self.stack.setCurrentWidget(self.tabs)

    def open_cluster(self, cid: int):
        i = self._find_tab(lambda w: isinstance(w, ClusterView) and w.cid == cid)
        if i < 0:
            cv = ClusterView(self.db, cid)
            cv.openPaper.connect(lambda pid, pg: self.open_paper(pid, pg))
            cv.changed.connect(lambda cv=cv: (self.library.refresh(),
                                              self._retitle_cluster(cv)))
            i = self.tabs.addTab(cv, f"▦ {cv.title()}")
        self.tabs.setCurrentIndex(i)
        self.tabs.widget(i).reload()
        self.stack.setCurrentWidget(self.tabs)

    def _retitle_cluster(self, cv):
        i = self.tabs.indexOf(cv)
        if i >= 0:
            self.tabs.setTabText(i, f"▦ {cv.title()}")

    def close_tab(self, i: int):
        w = self.tabs.widget(i)
        if isinstance(w, PdfView):
            w.close_doc()
        self.tabs.removeTab(i)
        w.deleteLater()
        if self.tabs.count() == 0:
            self.stack.setCurrentWidget(self.welcome)
            self._update_controls()

    def close_paper_tab(self, pid):
        i = self._find_tab(lambda w: isinstance(w, PdfView) and w.paper["id"] == pid)
        if i >= 0:
            self.close_tab(i)

    def close_cluster_tab(self, cid):
        i = self._find_tab(lambda w: isinstance(w, ClusterView) and w.cid == cid)
        if i >= 0:
            self.close_tab(i)

    def _tab_changed(self, _i):
        self._update_controls()

    def _update_controls(self):
        v = self.current_view()
        for a in (self.a_zoom_in, self.a_zoom_out, self.a_fit, self.a_search, self.a_info, self.a_export,
                  self.a_star):
            a.setEnabled(v is not None)
        self._sync_star()
        self.page_spin.setEnabled(v is not None)
        self.notes_panel.set_paper(v.paper if v else None)
        self.ask_panel.set_view(v)
        if v:
            self.zoom_label.setText(f"{round(v.zoom * 100)}%")
            self._page_changed(v.current_page(), v.doc.page_count)
            self.setWindowTitle(f"{v.paper['title'] or Path(v.paper['pdf_path']).name} — {APP_NAME}")
        else:
            self.zoom_label.setText("—")
            self.page_total.setText("/ 0")
            self.setWindowTitle(APP_NAME)
        if self.search_bar.isVisible():
            self.search_bar.close_bar()

    def _page_changed(self, page, total):
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(max(1, total))
        self.page_spin.setValue(page + 1)
        self.page_spin.blockSignals(False)
        self.page_total.setText(f"/ {total}")

    # ---- actions from viewer ---------------------------------------------
    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        QTimer.singleShot(0, self, self._fit_docks)       # lần bố trí đầu của Qt chưa theo độ rộng đã lưu

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self.panels.resized(ev.size().width())
        self._fit_docks()
        self._last_w = self.width()

    def eventFilter(self, obj, ev):  # noqa: N802
        # người dùng kéo vạch chia (cột đổi cỡ, cửa sổ thì không) → nhớ độ rộng mới
        if (ev.type() == QEvent.Resize and not self._fitting and self.width() == self._last_w
                and QGuiApplication.mouseButtons() & Qt.LeftButton):
            for i, d in self.docks.items():
                if obj is d and d.width() > 100:
                    self._dock_w[i] = d.width()
        return super().eventFilter(obj, ev)

    def _fit_docks(self):
        opened = [i for i, d in self.docks.items() if not d.isHidden()]
        w = fit_side_widths(self.width(), {i: self._dock_w[i] for i in opened}, center=420)
        self._fitting = True
        try:
            self.resizeDocks([self.docks[i] for i in opened], [w[i] for i in opened], Qt.Horizontal)
        finally:
            self._fitting = False

    def _dock_toggled(self, i: int):
        self.panels.user_toggled(i)
        self._fit_docks()

    def _set_dock(self, i: int, on: bool):
        d = self.docks[i]
        if on == (not d.isHidden()):
            return
        d.setVisible(on)
        self._fit_docks()

    def _show_side(self, widget):
        self.right.show()
        self._dock_toggled(1)
        self.side.setCurrentWidget(widget)

    def _translate(self, text):
        self._show_side(self.term_panel)
        self.term_panel.translate_text(text)

    def _lookup(self, view, page, rects, text):
        self._show_side(self.term_panel)
        self.term_panel.lookup(view, page, rects, text)

    def _ask(self, text):
        self._show_side(self.ask_panel)
        self.ask_panel.prefill(text)

    def _add_result(self, view, page, text):
        d = AddResultDialog(self.db, view.paper, page, text, self)
        if d.exec():
            self.library.refresh()
            i = self._find_tab(lambda w: isinstance(w, ClusterView) and w.cid == d.cluster_id)
            if i >= 0:
                self.tabs.widget(i).reload()
            self.statusBar().showMessage("Đã thêm vào bảng kết quả.", 4000)

    def _jump_to_highlight(self, page, rects):
        v = self.current_view()
        if v:
            v.goto(page, rects[0][1] if rects else None, center=True)
            v.flash_rects(page, rects, 1500)

    def _edit_highlight(self, h):
        v = self.current_view()
        if v:
            v.edit_note(h)

    def _reload_highlights(self):
        v = self.current_view()
        if v:
            v.reload_highlights()
        self.notes_panel.refresh()

    # ---- library actions -------------------------------------------------
    def refresh_all(self):
        self.library.refresh()
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, ClusterView):
                w.reload()

    def fetch_dialog(self, initial: str = ""):
        d = FetchDialog(self.db, self, initial if isinstance(initial, str) else "")
        d.paperAdded.connect(lambda pid: (self.library.refresh(), self.open_paper(pid)))
        d.exec()

    def open_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Mở PDF", str(Path.home()), "PDF (*.pdf)")
        for p in paths:
            self.import_pdf(p)

    def import_pdf(self, path: str):
        self.statusBar().showMessage(f"Đang nhập {Path(path).name}…")
        run_task(lambda prog: library.import_local(self.db, path, prog),
                 on_progress=lambda s: self.statusBar().showMessage(s),
                 on_done=lambda pid: (self.statusBar().showMessage("Đã thêm vào thư viện.", 3000),
                                      self.library.refresh(), self.open_paper(pid)),
                 on_error=lambda e: QMessageBox.warning(self, APP_NAME, f"Không nhập được file: {e}"))

    def edit_paper(self, pid):
        p = self.db.paper(pid)
        if p and PaperInfoDialog(self.db, p, self).exec():
            self.refresh_all()
            i = self._find_tab(lambda w: isinstance(w, PdfView) and w.paper["id"] == pid)
            if i >= 0:
                w = self.tabs.widget(i)
                w.paper = self.db.paper(pid)
                t = w.paper["title"]
                self.tabs.setTabText(i, t[:28] + ("…" if len(t) > 28 else ""))

    def export_pdf(self):
        v = self.current_view()
        if not v:
            return
        name = Path(v.paper["pdf_path"]).stem + "-annotated.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "Xuất PDF có highlight", str(Path.home() / name),
                                              "PDF (*.pdf)")
        if path:
            try:
                v.export_annotated(path)
                self.statusBar().showMessage(f"Đã xuất: {path}", 5000)
            except Exception as e:  # noqa: BLE001
                QMessageBox.warning(self, APP_NAME, f"Lỗi khi xuất: {e}")

    # ---- theme / settings ------------------------------------------------
    def set_starred(self, pid: int, on: bool):
        self.db.update_paper(pid, starred=1 if on else 0)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfView) and w.paper["id"] == pid:
                w.paper = self.db.paper(pid)
        self.library.refresh_papers()
        self._sync_star()
        self.statusBar().showMessage("Đã gắn sao." if on else "Đã bỏ sao.", 2500)

    def _sync_star(self):
        v = self.current_view()
        on = bool(v and self.db.paper(v.paper["id"]) and self.db.paper(v.paper["id"])["starred"])
        self.a_star.blockSignals(True)
        self.a_star.setChecked(on)
        self.a_star.setText("★ Đã gắn sao" if on else "☆ Gắn sao")
        self.overflow.schedule()
        self.a_star.blockSignals(False)

    def set_dark(self, dark: bool):
        self.dark = dark
        self.ask_panel.set_dark(dark)
        apply_theme(QApplication.instance(), dark)
        self.a_theme.setText("☀" if dark else "🌙")
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfView):
                w.set_dark(dark)

    def toggle_theme(self):
        self.settings.theme = "light" if self.dark else "dark"
        self.settings.save()
        self.set_dark(not self.dark)

    def settings_dialog(self):
        if SettingsDialog(self.settings, self).exec():
            self.set_dark(resolve_dark(self.settings.theme))
            for i in range(self.tabs.count()):
                w = self.tabs.widget(i)
                if isinstance(w, PdfView):
                    w.apply_page_colors()

    # ---- window state / dnd ----------------------------------------------
    def _restore_layout(self):
        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))
        if self.settings.window_state:
            self.restoreState(QByteArray.fromBase64(self.settings.window_state.encode()))

    def closeEvent(self, ev):  # noqa: N802
        self.notes_panel.flush()
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            if isinstance(w, PdfView):
                w.save_state()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.panels.restore_for_save()
        self.settings.side_widths = [self._dock_w[0], self._dock_w[1]]
        self.settings.window_state = bytes(self.saveState().toBase64()).decode()
        self.settings.save()
        super().closeEvent(ev)

    def dragEnterEvent(self, ev):  # noqa: N802
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):  # noqa: N802
        for u in ev.mimeData().urls():
            p = u.toLocalFile()
            if p.lower().endswith(".pdf"):
                self.import_pdf(p)
            elif u.scheme().startswith("http"):
                self.fetch_dialog(u.toString())
