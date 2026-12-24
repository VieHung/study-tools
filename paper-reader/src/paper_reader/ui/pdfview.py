"""Trình xem PDF: cuộn liên tục, phóng to/thu nhỏ, chọn chữ, tô màu, ghi chú, link nội bộ, tìm kiếm."""
from __future__ import annotations

from collections import OrderedDict

import pymupdf as fitz
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QGuiApplication, QImage, QKeySequence,
                           QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QInputDialog, QMenu, QScrollArea, QToolButton,
                               QToolTip, QVBoxLayout, QWidget)

from .. import pdftext
from .tasks import run_task

PAGE_GAP = 14
MIN_ZOOM, MAX_ZOOM = 0.3, 5.0


class PageWidget(QWidget):
    def __init__(self, view: "PdfView", index: int):
        super().__init__()
        self.view, self.index = view, index
        self.setMouseTracking(True)
        self.setCursor(Qt.IBeamCursor)

    def to_pdf(self, p: QPointF) -> fitz.Point:
        z = self.view.zoom
        return fitz.Point(p.x() / z, p.y() / z)

    def paintEvent(self, ev):  # noqa: N802
        v = self.view
        qp = QPainter(self)
        pm = v.pixmap_for(self.index)
        if pm is not None:
            qp.drawPixmap(0, 0, pm)
        else:
            qp.fillRect(self.rect(), QColor("#ffffff"))
        z = v.zoom
        dark_page = v.inverted
        # highlights
        for h in v.hl_by_page.get(self.index, []):
            col = QColor(h["color"])
            col.setAlpha(110 if dark_page else 95)
            if not dark_page:
                qp.setCompositionMode(QPainter.CompositionMode_Multiply)
                col.setAlpha(255)
            for r in h["rects"]:
                qp.fillRect(QRectF(r[0] * z, r[1] * z, (r[2] - r[0]) * z, (r[3] - r[1]) * z), col)
            qp.setCompositionMode(QPainter.CompositionMode_SourceOver)
            if h.get("note"):
                r = h["rects"][0]
                mark = QRectF(self.width() - 16, r[1] * z, 10, 10)
                qp.setBrush(QColor(h["color"]))
                qp.setPen(QPen(QColor("#555555"), 1))
                qp.drawRoundedRect(mark, 2, 2)
        # search hits
        if v.search_hits.get(self.index):
            pen = QPen(QColor("#ff9800"), 2)
            for i, r in enumerate(v.search_hits[self.index]):
                cur = v.search_current == (self.index, i)
                qp.setPen(pen if not cur else QPen(QColor("#e53935"), 2.5))
                qp.setBrush(QColor(255, 152, 0, 60) if cur else Qt.NoBrush)
                qp.drawRect(QRectF(r.x0 * z, r.y0 * z, r.width * z, r.height * z))
        # flash
        if v.flash and v.flash[0] == self.index:
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(47, 111, 235, 70))
            for r in v.flash[1]:
                qp.drawRect(QRectF(r[0] * z, r[1] * z, (r[2] - r[0]) * z, (r[3] - r[1]) * z))
        # selection
        if v.sel_page == self.index and v.sel_rects:
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(47, 111, 235, 80))
            for r in v.sel_rects:
                qp.drawRect(QRectF(r[0] * z, r[1] * z, (r[2] - r[0]) * z, (r[3] - r[1]) * z))
        qp.end()

    # --- mouse ---------------------------------------------------------
    def mousePressEvent(self, ev):  # noqa: N802
        self.view.page_press(self, ev)

    def mouseMoveEvent(self, ev):  # noqa: N802
        self.view.page_move(self, ev)

    def mouseReleaseEvent(self, ev):  # noqa: N802
        self.view.page_release(self, ev)

    def mouseDoubleClickEvent(self, ev):  # noqa: N802
        self.view.page_double_click(self, ev)

    def contextMenuEvent(self, ev):  # noqa: N802
        self.view.page_context_menu(self, ev)


class SelectionPopup(QFrame):
    """Thanh công cụ nhỏ hiện cạnh đoạn vừa chọn."""

    def __init__(self, view: "PdfView"):
        super().__init__(view.viewport())
        self.view = view
        self.setObjectName("popup")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(2)
        self.color_btns = []
        for name, col in view.settings.highlight_colors.items():
            b = QToolButton()
            b.setToolTip(f"Tô màu {name.lower()} (H)")
            b.setFixedSize(22, 22)
            b.setStyleSheet(f"QToolButton {{ background: {col}; border-radius: 11px; border: 1px solid #888; }}")
            b.clicked.connect(lambda _=False, c=col: view.highlight_selection(c))
            lay.addWidget(b)
        sep = QFrame()
        sep.setFrameShape(QFrame.VLine)
        lay.addWidget(sep)
        for text, tip, fn in [
            ("Ghi chú", "Tô màu và ghi chú (N)", lambda: view.highlight_selection(None, ask_note=True)),
            ("Dịch", "Dịch đoạn này sang tiếng Việt (T)", view.emit_translate),
            ("Thuật ngữ", "Tra thuật ngữ + bài được cite (E)", view.emit_lookup),
            ("Hỏi", "Hỏi AI về đoạn này", view.emit_ask),
            ("+ Kết quả", "Thêm vào bảng kết quả của cụm bài toán", view.emit_add_result),
            ("Chép", "Sao chép (Ctrl+C)", view.copy_selection),
        ]:
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            lay.addWidget(b)
        self.hide()


class PdfView(QScrollArea):
    pageChanged = Signal(int, int)
    zoomChanged = Signal(float)
    translateRequested = Signal(str)
    lookupRequested = Signal(int, list, str)
    askRequested = Signal(str)
    addResultRequested = Signal(int, str)
    highlightsChanged = Signal()
    refsReady = Signal()

    def __init__(self, paper: dict, db, settings, dark: bool, parent=None):
        super().__init__(parent)
        self.paper, self.db, self.settings = paper, db, settings
        self.doc = fitz.open(paper["pdf_path"])
        self.dark = dark
        self.zoom = float(paper.get("zoom") or 1.3)
        self._pref_zoom = self.zoom      # mức người dùng chọn; khung hẹp thì tạm thu nhỏ hơn mức này
        self._zoom_mode = ""             # "" chưa rõ (xét khi hiện lần đầu) | auto | fit | manual
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(80)
        self._fit_timer.timeout.connect(self._refit)
        self.cache: OrderedDict[tuple, QPixmap] = OrderedDict()
        self.words: dict[int, list] = {}
        self.links: dict[int, list] = {}
        self.names: dict | None = None
        self.refs: list[pdftext.RefEntry] | None = None
        self.ref_start = None
        self.hl_by_page: dict[int, list] = {}
        self.search_hits: dict[int, list] = {}
        self.search_order: list[tuple[int, int]] = []
        self.search_current: tuple[int, int] | None = None
        self.flash: tuple[int, list] | None = None
        self.back_stack: list[tuple[int, float]] = []
        self.sel_page: int | None = None
        self.sel_rects: list[tuple] = []
        self.sel_text = ""
        self._anchor: tuple[int, int] | None = None
        self._press_pos: QPoint | None = None
        self._dragging = False
        self._current_page = -1

        self.setWidgetResizable(False)
        self.setAlignment(Qt.AlignHCenter)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.vbox.setContentsMargins(PAGE_GAP, PAGE_GAP, PAGE_GAP, PAGE_GAP)
        self.vbox.setSpacing(PAGE_GAP)
        self.pages = []
        for i in range(self.doc.page_count):
            pw = PageWidget(self, i)
            self.pages.append(pw)
            self.vbox.addWidget(pw, 0, Qt.AlignHCenter)
        self.setWidget(self.container)
        self.popup = SelectionPopup(self)
        self.verticalScrollBar().valueChanged.connect(self._on_scroll)
        self.apply_page_colors()
        self._relayout()
        self.reload_highlights()

        try:
            self.names = self.doc.resolve_names()
        except Exception:  # noqa: BLE001
            self.names = None
        run_task(self._load_refs, paper["pdf_path"], on_done=self._refs_loaded)

        for seq, fn in [(QKeySequence.Copy, self.copy_selection),
                        (QKeySequence("Esc"), self.clear_selection),
                        (QKeySequence("Alt+Left"), self.go_back),
                        (QKeySequence("H"), lambda: self.sel_text and self.highlight_selection(self.settings.default_color)),
                        (QKeySequence("N"), lambda: self.sel_text and self.highlight_selection(None, True)),
                        (QKeySequence("T"), self.emit_translate),
                        (QKeySequence("E"), self.emit_lookup)]:
            sc = QShortcut(seq, self)
            sc.setContext(Qt.WidgetWithChildrenShortcut)
            sc.activated.connect(fn)
        QTimer.singleShot(0, lambda: self.goto(int(paper.get("last_page") or 0)))

    # ---- refs (nền) ------------------------------------------------------
    @staticmethod
    def _load_refs(progress, path):
        with fitz.open(path) as d:
            return pdftext.extract_references(d), pdftext.find_reference_section(d)

    def _refs_loaded(self, res):
        self.refs, self.ref_start = res
        self.refsReady.emit()

    # ---- rendering -------------------------------------------------------
    def apply_page_colors(self):
        self.inverted = self.dark and self.settings.invert_pdf_in_dark
        self.cache.clear()
        bg = "#18191b" if self.dark else "#e9e9e6"
        self.container.setStyleSheet(f"background: {bg};")
        self.viewport().setStyleSheet(f"background: {bg};")
        for p in self.pages:
            p.update()

    def set_dark(self, dark: bool):
        self.dark = dark
        self.apply_page_colors()

    def pixmap_for(self, i: int) -> QPixmap | None:
        dpr = self.devicePixelRatioF()
        key = (i, round(self.zoom, 3), dpr, self.inverted)
        pm = self.cache.get(key)
        if pm is not None:
            self.cache.move_to_end(key)
            return pm
        try:
            pix = self.doc[i].get_pixmap(matrix=fitz.Matrix(self.zoom * dpr, self.zoom * dpr), alpha=False)
        except Exception:  # noqa: BLE001
            return None
        img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).copy()
        if self.inverted:
            img.invertPixels()
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(dpr)
        self.cache[key] = pm
        while len(self.cache) > 14:
            self.cache.popitem(last=False)
        return pm

    def _relayout(self):
        maxw = 0
        for i, pw in enumerate(self.pages):
            r = self.doc[i].rect
            w, h = int(r.width * self.zoom), int(r.height * self.zoom)
            pw.setFixedSize(w, h)
            maxw = max(maxw, w)
        self.container.adjustSize()

    # ---- position / navigation -------------------------------------------
    def _top_position(self) -> tuple[int, float]:
        y = self.verticalScrollBar().value()
        for pw in self.pages:
            if pw.y() + pw.height() + PAGE_GAP / 2 > y:
                return pw.index, max(0.0, (y - pw.y()) / self.zoom)
        return len(self.pages) - 1, 0.0

    def current_page(self) -> int:
        y = self.verticalScrollBar().value() + self.viewport().height() * 0.35
        for pw in self.pages:
            if pw.y() + pw.height() + PAGE_GAP / 2 > y:
                return pw.index
        return len(self.pages) - 1

    def goto(self, page: int, y_pt: float | None = None, remember: bool = False, center: bool = False):
        page = max(0, min(page, len(self.pages) - 1))
        if remember:
            self.back_stack.append(self._top_position())
        pw = self.pages[page]
        y = pw.y() + (y_pt * self.zoom if y_pt is not None else 0) - (PAGE_GAP if y_pt is None else 40)
        if center and y_pt is not None:
            y = pw.y() + y_pt * self.zoom - self.viewport().height() / 3
        self.verticalScrollBar().setValue(int(max(0, y)))
        self._on_scroll()

    def go_back(self):
        if self.back_stack:
            p, y = self.back_stack.pop()
            self.goto(p, y)

    def set_zoom(self, z: float):
        z = max(MIN_ZOOM, min(MAX_ZOOM, z))
        if abs(z - self.zoom) < 1e-3:
            return
        page, y = self._top_position()
        self.zoom = z
        self.cache.clear()
        self.popup.hide()
        self._relayout()
        self.goto(page, y)
        self.zoomChanged.emit(z)

    def _manual_zoom(self, z: float):
        self._zoom_mode = "manual"
        self.set_zoom(z)
        self._pref_zoom = self.zoom

    def zoom_in(self):
        self._manual_zoom(self.zoom * 1.15)

    def zoom_out(self):
        self._manual_zoom(self.zoom / 1.15)

    def _fit_zoom(self) -> float:
        maxw = max(self.doc[i].rect.width for i in range(min(3, self.doc.page_count)))
        # trừ sẵn thanh cuộn dọc: nếu không, cuộn dọc hiện ra lại làm trang tràn ngang
        bar = 0 if self.verticalScrollBar().isVisible() else self.verticalScrollBar().sizeHint().width()
        return (self.viewport().width() - bar - 2 * PAGE_GAP - 8) / maxw

    def fit_width(self):
        self._zoom_mode = "fit"
        self.set_zoom(self._fit_zoom())
        self._pref_zoom = self.zoom

    def _refit(self):
        """Khung đổi cỡ: “vừa khung” thì bám theo; “auto” thì chỉ thu nhỏ khi trang tràn, rộng ra trả về mức cũ;
        người dùng đã tự phóng to/thu nhỏ thì giữ nguyên."""
        if not self.isVisible() or self.viewport().width() < 80:
            return
        fit = self._fit_zoom()
        if not self._zoom_mode:   # bài lưu ở mức phóng to hẳn (cố ý xem kỹ) thì tôn trọng
            self._zoom_mode = "manual" if self._pref_zoom > 1.4 * fit and self.viewport().width() > 700 else "auto"
        if self._zoom_mode == "fit":
            self.set_zoom(fit)
        elif self._zoom_mode == "auto":
            self.set_zoom(min(self._pref_zoom, fit))

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self._fit_timer.start()

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        self._fit_timer.start()

    def wheelEvent(self, ev):  # noqa: N802
        if ev.modifiers() & Qt.ControlModifier:
            self.zoom_in() if ev.angleDelta().y() > 0 else self.zoom_out()
            ev.accept()
            return
        super().wheelEvent(ev)

    def _on_scroll(self):
        self.popup.hide()
        cp = self.current_page()
        if cp != self._current_page:
            self._current_page = cp
            self.pageChanged.emit(cp, len(self.pages))

    def flash_rects(self, page: int, rects: list, ms: int = 2500):
        self.flash = (page, rects)
        self.pages[page].update()

        def clear():
            if self.flash and self.flash[0] == page:
                self.flash = None
                if page < len(self.pages):
                    self.pages[page].update()
        QTimer.singleShot(ms, clear)

    def show_term(self, page: int, term: str):
        """Nhảy tới trang và nhấp nháy các vị trí của thuật ngữ."""
        hits = self.doc[page].search_for(term) if term else []
        if hits:
            self.goto(page, hits[0].y0, remember=True, center=True)
            self.flash_rects(page, [tuple(h) for h in hits], 4000)
        else:
            self.goto(page, remember=True)

    # ---- text geometry ---------------------------------------------------
    def words_of(self, i: int) -> list:
        if i not in self.words:
            self.words[i] = self.doc[i].get_text("words")
        return self.words[i]

    def links_of(self, i: int) -> list:
        if i not in self.links:
            try:
                self.links[i] = self.doc[i].get_links()
            except Exception:  # noqa: BLE001
                self.links[i] = []
        return self.links[i]

    def word_index_at(self, i: int, pt: fitz.Point, nearest: bool = True) -> int | None:
        words = self.words_of(i)
        best, bd = None, 1e18
        for k, w in enumerate(words):
            x0, y0, x1, y1 = w[:4]
            if x0 <= pt.x <= x1 and y0 <= pt.y <= y1:
                return k
            if nearest:
                dx = max(x0 - pt.x, 0, pt.x - x1)
                dy = max(y0 - pt.y, 0, pt.y - y1)
                d = dx * dx + 4 * dy * dy
                if d < bd:
                    best, bd = k, d
        return best

    def _snap_end(self, i: int, ak: int, k: int | None, pt: fitz.Point) -> int | None:
        """Chỉ tính từ ở cuối vùng kéo khi con trỏ đã đi qua ~1/3 từ đó (tránh dính thêm từ bên cạnh)."""
        if k is None or k == ak:
            return k
        x0, y0, x1, y1 = self.words_of(i)[k][:4]
        if not (y0 - 2 <= pt.y <= y1 + 2):
            return k
        part = (x1 - x0) / 3
        if k > ak and pt.x < x0 + part:
            return k - 1
        if k < ak and pt.x > x1 - part:
            return k + 1
        return k

    def _select_range(self, i: int, a: int, b: int):
        words = self.words_of(i)
        lo, hi = min(a, b), max(a, b)
        lines: OrderedDict[tuple, list] = OrderedDict()
        for w in words[lo: hi + 1]:
            lines.setdefault((w[5], w[6]), []).append(w)
        rects, parts = [], []
        for ws in lines.values():
            rects.append((min(w[0] for w in ws), min(w[1] for w in ws),
                          max(w[2] for w in ws), max(w[3] for w in ws)))
            parts.append(" ".join(w[4] for w in ws))
        self.sel_page, self.sel_rects = i, rects
        self.sel_text = pdftext.clean_text("\n".join(parts))
        self.pages[i].update()

    def clear_selection(self):
        p = self.sel_page
        self.sel_page, self.sel_rects, self.sel_text = None, [], ""
        self.popup.hide()
        if p is not None:
            self.pages[p].update()

    def copy_selection(self):
        if self.sel_text:
            QGuiApplication.clipboard().setText(self.sel_text)

    def _link_at(self, i: int, pt: fitz.Point) -> dict | None:
        for lk in self.links_of(i):
            if lk["from"].contains(pt):
                return lk
        return None

    def _hl_at(self, i: int, pt: fitz.Point) -> dict | None:
        for h in self.hl_by_page.get(i, []):
            for r in h["rects"]:
                if fitz.Rect(r).contains(pt):
                    return h
        return None

    # ---- mouse handlers --------------------------------------------------
    def page_press(self, pw: PageWidget, ev):
        if ev.button() != Qt.LeftButton:
            return
        self.setFocus()
        self.popup.hide()
        pt = pw.to_pdf(ev.position())
        self._press_pos = ev.globalPosition().toPoint()
        self._dragging = False
        k = self.word_index_at(pw.index, pt, nearest=True)
        self._anchor = (pw.index, k) if k is not None else None
        if ev.modifiers() & Qt.ShiftModifier and self.sel_page == pw.index and k is not None:
            return
        if self.sel_page is not None:
            old = self.sel_page
            self.sel_page, self.sel_rects, self.sel_text = None, [], ""
            self.pages[old].update()

    def page_move(self, pw: PageWidget, ev):
        pt = pw.to_pdf(ev.position())
        if ev.buttons() & Qt.LeftButton and self._anchor:
            if self._press_pos and (ev.globalPosition().toPoint() - self._press_pos).manhattanLength() < 4:
                return
            self._dragging = True
            ai, ak = self._anchor
            gp = pw.mapTo(self.container, ev.position().toPoint())
            target = self._page_at_container_y(gp.y())
            if target is None:
                return
            if target.index == ai:
                tp = target.to_pdf(QPointF(target.mapFrom(self.container, gp)))
                k = self._snap_end(ai, ak, self.word_index_at(ai, tp), tp)
            elif target.index > ai:
                k = len(self.words_of(ai)) - 1
            else:
                k = 0
            if k is not None:
                self._select_range(ai, ak, k)
            self._autoscroll(ev)
            return
        # hover
        lk = self._link_at(pw.index, pt)
        if lk:
            pw.setCursor(Qt.PointingHandCursor)
            tip = self._link_tooltip(lk)
            if tip:
                QToolTip.showText(ev.globalPosition().toPoint(), tip, pw)
            return
        h = self._hl_at(pw.index, pt)
        if h and h.get("note"):
            QToolTip.showText(ev.globalPosition().toPoint(), h["note"], pw)
        pw.setCursor(Qt.IBeamCursor if self.word_index_at(pw.index, pt, nearest=False) is not None
                     else Qt.ArrowCursor)

    def _autoscroll(self, ev):
        vp = self.viewport().mapFromGlobal(ev.globalPosition().toPoint())
        sb = self.verticalScrollBar()
        if vp.y() < 20:
            sb.setValue(sb.value() - 20)
        elif vp.y() > self.viewport().height() - 20:
            sb.setValue(sb.value() + 20)

    def _page_at_container_y(self, y: int) -> PageWidget | None:
        for pw in self.pages:
            if y < pw.y() + pw.height() + PAGE_GAP / 2:
                return pw
        return self.pages[-1] if self.pages else None

    def page_release(self, pw: PageWidget, ev):
        if ev.button() != Qt.LeftButton:
            return
        pt = pw.to_pdf(ev.position())
        if not self._dragging:
            lk = self._link_at(pw.index, pt)
            if lk:
                self._follow_link(lk)
                return
            h = self._hl_at(pw.index, pt)
            if h:
                self._highlight_menu(h, ev.globalPosition().toPoint())
                return
            self.clear_selection()
            return
        self._dragging = False
        if self.sel_text:
            self._show_popup()

    def page_double_click(self, pw: PageWidget, ev):
        pt = pw.to_pdf(ev.position())
        k = self.word_index_at(pw.index, pt, nearest=False)
        if k is None:
            return
        self._select_range(pw.index, k, k)
        w = self.words_of(pw.index)[k][4]
        self.sel_text = w.strip(".,;:()[]{}\"'“”")
        self._show_popup()

    def page_context_menu(self, pw: PageWidget, ev):
        m = QMenu(self)
        if self.sel_text:
            for name, col in self.settings.highlight_colors.items():
                m.addAction(f"Tô màu {name.lower()}", lambda c=col: self.highlight_selection(c))
            m.addAction("Tô màu + ghi chú…", lambda: self.highlight_selection(None, True))
            m.addSeparator()
            m.addAction("Dịch sang tiếng Việt", self.emit_translate)
            m.addAction("Tra thuật ngữ", self.emit_lookup)
            m.addAction("Hỏi AI", self.emit_ask)
            m.addAction("Thêm vào bảng kết quả…", self.emit_add_result)
            m.addAction("Sao chép", self.copy_selection)
        m.addAction("Ghi chú cho trang này…", lambda: self.page_note(pw.index))
        if self.back_stack:
            m.addAction("Quay lại (Alt+←)", self.go_back)
        m.exec(ev.globalPos())

    def _show_popup(self):
        if not self.sel_rects or self.sel_page is None:
            return
        pw = self.pages[self.sel_page]
        r = self.sel_rects[-1]
        z = self.zoom
        pos = pw.mapTo(self.viewport(), QPoint(int(r[0] * z), int(r[3] * z) + 6))
        self.popup.adjustSize()
        x = max(4, min(pos.x(), self.viewport().width() - self.popup.width() - 4))
        y = pos.y()
        if y + self.popup.height() > self.viewport().height() - 4:
            top = pw.mapTo(self.viewport(), QPoint(0, int(self.sel_rects[0][1] * z)))
            y = top.y() - self.popup.height() - 6
        self.popup.move(x, max(4, y))
        self.popup.show()
        self.popup.raise_()

    # ---- links -----------------------------------------------------------
    def _link_dest(self, lk: dict) -> tuple[int, float | None, float | None] | None:
        if lk.get("kind") not in (fitz.LINK_GOTO, fitz.LINK_NAMED):
            return None
        return pdftext._link_target(self.doc, lk, self.names)

    def _link_tooltip(self, lk: dict) -> str:
        if lk.get("kind") == fitz.LINK_URI:
            return lk.get("uri", "")
        dest = self._link_dest(lk)
        if not dest:
            return ""
        p, y, x = dest
        if self.refs and self.ref_start and p >= self.ref_start[0]:
            r = pdftext._ref_at(self.refs, p, y, x)
            if r:
                return f"<div style='max-width:420px'>{r.short(400)}</div>"
        return f"Đi tới trang {p + 1}"

    def _follow_link(self, lk: dict):
        if lk.get("kind") == fitz.LINK_URI and lk.get("uri"):
            QDesktopServices.openUrl(QUrl(lk["uri"]))
            return
        dest = self._link_dest(lk)
        if dest:
            p, y, _ = dest
            self.goto(p, y, remember=True)

    # ---- highlights ------------------------------------------------------
    def reload_highlights(self):
        self.hl_by_page.clear()
        for h in self.db.highlights(self.paper["id"]):
            self.hl_by_page.setdefault(h["page"], []).append(h)
        for p in self.pages:
            p.update()

    def highlight_selection(self, color: str | None, ask_note: bool = False):
        if not self.sel_text or self.sel_page is None:
            return
        note = ""
        if ask_note:
            note, ok = QInputDialog.getMultiLineText(self, "Ghi chú", "Ghi chú cho đoạn được tô:")
            if not ok:
                return
        col = color or self.settings.default_color
        self.db.add_highlight(self.paper["id"], self.sel_page, self.sel_rects, col, self.sel_text, note)
        self.clear_selection()
        self.reload_highlights()
        self.highlightsChanged.emit()

    def page_note(self, page: int):
        note, ok = QInputDialog.getMultiLineText(self, "Ghi chú trang", f"Ghi chú cho trang {page + 1}:")
        if ok and note.strip():
            r = self.doc[page].rect
            self.db.add_highlight(self.paper["id"], page, [(r.width - 30, 20, r.width - 20, 30)],
                                  "#b0bec5", f"[Ghi chú trang {page + 1}]", note.strip())
            self.reload_highlights()
            self.highlightsChanged.emit()

    def _highlight_menu(self, h: dict, gpos: QPoint):
        m = QMenu(self)
        m.addAction("Sửa ghi chú…", lambda: self.edit_note(h))
        sub = m.addMenu("Đổi màu")
        for name, col in self.settings.highlight_colors.items():
            sub.addAction(name, lambda c=col: self._recolor(h, c))
        m.addAction("Sao chép đoạn", lambda: QGuiApplication.clipboard().setText(h["text"]))
        m.addAction("Dịch đoạn này", lambda: self.translateRequested.emit(h["text"]))
        m.addSeparator()
        m.addAction("Xóa highlight", lambda: self._delete_hl(h))
        m.exec(gpos)

    def edit_note(self, h: dict):
        note, ok = QInputDialog.getMultiLineText(self, "Ghi chú", "Ghi chú:", h.get("note", ""))
        if ok:
            self.db.update_highlight(h["id"], note=note)
            self.reload_highlights()
            self.highlightsChanged.emit()

    def _recolor(self, h, c):
        self.db.update_highlight(h["id"], color=c)
        self.reload_highlights()
        self.highlightsChanged.emit()

    def _delete_hl(self, h):
        self.db.delete_highlight(h["id"])
        self.reload_highlights()
        self.highlightsChanged.emit()

    # ---- emit actions ----------------------------------------------------
    def emit_translate(self):
        if self.sel_text:
            self.popup.hide()
            self.translateRequested.emit(self.sel_text)

    def emit_lookup(self):
        if self.sel_text and self.sel_page is not None:
            self.popup.hide()
            self.lookupRequested.emit(self.sel_page, list(self.sel_rects), self.sel_text)

    def emit_ask(self):
        if self.sel_text:
            self.popup.hide()
            self.askRequested.emit(self.sel_text)

    def emit_add_result(self):
        if self.sel_text and self.sel_page is not None:
            self.popup.hide()
            self.addResultRequested.emit(self.sel_page, self.sel_text)

    # ---- search ----------------------------------------------------------
    def search(self, text: str) -> int:
        self.search_hits.clear()
        self.search_order = []
        self.search_current = None
        if text.strip():
            for i in range(self.doc.page_count):
                hits = self.doc[i].search_for(text)
                if hits:
                    self.search_hits[i] = hits
                    self.search_order += [(i, k) for k in range(len(hits))]
        for p in self.pages:
            p.update()
        if self.search_order:
            cp = self.current_page()
            idx = next((n for n, (pg, _) in enumerate(self.search_order) if pg >= cp), 0)
            self._goto_hit(idx)
        return len(self.search_order)

    def _goto_hit(self, n: int):
        if not self.search_order:
            return
        n %= len(self.search_order)
        self.search_current = self.search_order[n]
        pg, k = self.search_current
        self.goto(pg, self.search_hits[pg][k].y0, center=True)
        for p in self.pages:
            p.update()

    def search_step(self, delta: int) -> tuple[int, int]:
        if not self.search_order:
            return 0, 0
        cur = self.search_order.index(self.search_current) if self.search_current in self.search_order else -1
        self._goto_hit(cur + delta)
        return self.search_order.index(self.search_current) + 1, len(self.search_order)

    # ---- misc ------------------------------------------------------------
    def page_text(self, i: int | None = None) -> str:
        i = self.current_page() if i is None else i
        return pdftext.clean_text(self.doc[i].get_text())

    def save_state(self):
        try:
            self.db.update_paper(self.paper["id"], last_page=self.current_page(), zoom=self._pref_zoom)
        except Exception:  # noqa: BLE001
            pass

    def export_annotated(self, path: str):
        out = fitz.open(self.paper["pdf_path"])
        for page_no, hls in self.hl_by_page.items():
            page = out[page_no]
            for h in hls:
                if h["text"].startswith("[Ghi chú trang"):
                    a = page.add_text_annot(fitz.Point(h["rects"][0][0], h["rects"][0][1]), h["note"])
                else:
                    a = page.add_highlight_annot([fitz.Rect(r) for r in h["rects"]])
                    c = QColor(h["color"])
                    a.set_colors(stroke=(c.redF(), c.greenF(), c.blueF()))
                    if h["note"]:
                        a.set_info(content=h["note"])
                a.update()
        out.save(path)
        out.close()

    def close_doc(self):
        self.save_state()
        self.doc.close()

    def cursor_in_view(self) -> bool:
        return self.viewport().rect().contains(self.viewport().mapFromGlobal(QCursor.pos()))
