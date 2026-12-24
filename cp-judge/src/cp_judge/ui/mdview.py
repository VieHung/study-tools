"""Khung hiển thị Markdown + KaTeX (assets/statement.html) trong QWebEngineView, tạo lười."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget

ASSETS = Path(__file__).resolve().parent.parent / "assets"


def make_external_links_page_class():
    from PySide6.QtWebEngineCore import QWebEnginePage

    class ExternalLinksPage(QWebEnginePage):
        """Mở link trong trình duyệt hệ thống thay vì trong khung."""

        def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802
            if nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
                QDesktopServices.openUrl(url)
                return False
            return super().acceptNavigationRequest(url, nav_type, is_main_frame)

    return ExternalLinksPage


class MarkdownView(QWidget):
    def __init__(self, page: str = "statement.html", parent: QWidget | None = None):
        super().__init__(parent)
        self._page = page
        self.web = None
        self._ready = False
        self._queue: list[str] = []
        self.dark = False
        self._last: tuple | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self._lay = lay

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        if self.web is None:
            self._create()

    def _create(self):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.web = QWebEngineView(self)
        page = make_external_links_page_class()(self.web)
        self.web.setPage(page)
        page.setBackgroundColor(Qt.transparent)
        self.web.loadFinished.connect(self._loaded)
        self.web.load(QUrl.fromLocalFile(str(ASSETS / self._page)))
        self._lay.addWidget(self.web)

    def _loaded(self, ok: bool):
        self._ready = ok
        self.web.page().runJavaScript(f"setTheme({json.dumps(self.dark)})")
        q, self._queue = self._queue, []
        for code in q:
            self.web.page().runJavaScript(code)

    def call(self, fn: str, *args):
        code = f"{fn}({', '.join(json.dumps(a, ensure_ascii=False) for a in args)})"
        if self.web is not None and self._ready:
            self.web.page().runJavaScript(code)
        else:
            if fn in ("showDoc", "showEmpty"):  # chỉ giữ lần hiển thị cuối
                self._queue = [c for c in self._queue if not c.startswith(("showDoc(", "showEmpty("))]
            self._queue.append(code)

    def show_doc(self, md: str, meta: dict | None = None):
        self._last = ("showDoc", md, meta or {})
        self.call("showDoc", md, meta or {})

    def show_empty(self, html: str):
        self._last = ("showEmpty", html)
        self.call("showEmpty", html)

    def set_dark(self, dark: bool):
        self.dark = dark
        self.call("setTheme", dark)
