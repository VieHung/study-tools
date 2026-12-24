"""Các bảng bên phải: Thuật ngữ & Dịch, Ghi chú, Sổ thuật ngữ (tab Hỏi AI nằm ở chat.py)."""
from __future__ import annotations

import html
import re

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMenu, QPlainTextEdit, QPushButton,
                               QSplitter, QTextBrowser, QToolButton, QVBoxLayout, QWidget)

from .. import library, translate
from .responsive import FlowLayout
from .tasks import run_task

E = html.escape


def _label(text: str, muted=False, h=False) -> QLabel:
    lb = QLabel(text)
    lb.setWordWrap(True)
    if muted:
        lb.setProperty("muted", True)
    if h:
        lb.setProperty("h", True)
    return lb


def _browser() -> QTextBrowser:
    b = QTextBrowser()
    b.setOpenLinks(False)
    b.setOpenExternalLinks(False)
    b.document().setDocumentMargin(10)
    return b


CSS = """
<style>
h2 { font-size: 13pt; margin: 0 0 4px 0; }
h3 { font-size: 10.5pt; margin: 14px 0 4px 0; }
.muted { color: #888; }
.quote { margin: 4px 0 6px 0; padding-left: 8px; border-left: 3px solid #5b9dff; }
.vi { margin: 2px 0 8px 0; }
.err { color: #d9534f; }
a { text-decoration: none; }
</style>
"""


# ===========================================================================
class TermPanel(QWidget):
    """Dịch đoạn chọn và tra thuật ngữ (không dùng LLM)."""
    openPaper = Signal(int, int, str)  # paper_id, page, term to flash
    glossaryChanged = Signal()

    def __init__(self, db, settings):
        super().__init__()
        self.db, self.settings = db, settings
        self.result: dict | None = None
        self.passages: list[str] = []
        self.ctx = None  # (view, page, rects, text)
        self._req = 0  # tăng mỗi lần tra/dịch — kết quả của lần cũ về muộn sẽ bị bỏ qua
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        top = QHBoxLayout()
        self.status = _label(self.HINT, muted=True)
        self.status.setTextFormat(Qt.RichText)
        top.addWidget(self.status, 1)
        self.btn_close = QToolButton()
        self.btn_close.setText("✕")
        self.btn_close.setToolTip("Đóng kết quả (Esc) — chọn chữ khác trong PDF để tra tiếp")
        self.btn_close.setAutoRaise(True)
        self.btn_close.clicked.connect(self.clear)
        top.addWidget(self.btn_close, 0, Qt.AlignTop)
        lay.addLayout(top)
        sc = QShortcut(QKeySequence("Esc"), self)
        sc.setContext(Qt.WidgetWithChildrenShortcut)
        sc.activated.connect(self.clear)
        self.view = _browser()
        self.view.anchorClicked.connect(self._anchor)
        lay.addWidget(self.view, 1)
        self.note_label = _label("Ghi chú của bạn cho thuật ngữ này:", muted=True)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Giải thích theo cách hiểu của bạn…")
        self.note.setMaximumHeight(90)
        row = QHBoxLayout()
        self.btn_save = QPushButton("Lưu ghi chú")
        self.btn_save.clicked.connect(self._save_note)
        self.btn_redo = QPushButton("Tra lại")
        self.btn_redo.clicked.connect(lambda: self._run_lookup(force=True))
        row.addWidget(self.btn_save)
        row.addWidget(self.btn_redo)
        row.addStretch()
        lay.addWidget(self.note_label)
        lay.addWidget(self.note)
        lay.addLayout(row)
        self.clear()

    HINT = "Chọn chữ trong PDF → bấm <b>Dịch</b> hoặc <b>Thuật ngữ</b>."

    def clear(self):
        """Đóng kết quả hiện tại, quay về trạng thái trống; hủy kết quả đang chờ."""
        self._req += 1
        self.result, self.ctx, self.passages = None, None, []
        self._translations = {}
        self.note.clear()
        self._show_term_tools(False)
        self.btn_close.setVisible(False)
        self.status.setText(self.HINT)
        self.view.setHtml(CSS + "<p class='muted' style='margin-top:24px'>Mẹo: nhấp đúp vào một từ để chọn "
                          "nhanh từ đó, rồi bấm <b>Thuật ngữ</b> (phím E) hoặc <b>Dịch</b> (phím T).</p>")

    def _show_term_tools(self, on: bool):
        for w in (self.note_label, self.note, self.btn_save, self.btn_redo):
            w.setVisible(on)

    # ---- translate -------------------------------------------------------
    def translate_text(self, text: str):
        self._show_term_tools(False)
        self.btn_close.setVisible(True)
        self.result = None
        self._req += 1
        req = self._req
        src = library.pdftext.clean_text(text)
        self.status.setText("Đang dịch…")
        self._render_translation(src, None)
        run_task(lambda p: translate.translate(src, self.db, self.settings.translator),
                 on_done=lambda t: req == self._req and self._translated(src, t),
                 on_error=lambda e: req == self._req and self._render_translation(src, None, e))

    def _translated(self, src, t):
        self.status.setText("Bản dịch (máy dịch)")
        self._render_translation(src, t)

    def _render_translation(self, src: str, vi: str | None, err: str = ""):
        terms = []
        if len(src) < 5000:
            for g in self.db.glossary():
                if len(g["term"]) > 1 and re.search(rf"(?<!\w){re.escape(g['term'])}(?!\w)", src, re.I):
                    terms.append(g)
        h = [CSS, "<h3>Bản gốc</h3>", f"<div class='quote'>{E(src)}</div>", "<h3>Tiếng Việt</h3>"]
        if err:
            h.append(f"<p class='err'>{E(err)}</p>")
        elif vi is None:
            h.append("<p class='muted'>Đang dịch…</p>")
        else:
            h.append(f"<div class='vi'>{E(vi)}</div>")
        if terms:
            h.append("<h3>Thuật ngữ trong sổ của bạn</h3><ul>")
            for g in terms[:15]:
                extra = g["translation"] or g["expansion"]
                h.append(f"<li><a href='gloss:{E(g['term'])}'><b>{E(g['term'])}</b></a>"
                         f"{' — ' + E(extra) if extra else ''}</li>")
            h.append("</ul>")
        self.view.setHtml("".join(h))

    # ---- term lookup -----------------------------------------------------
    def lookup(self, view, page: int, rects: list, text: str):
        self.ctx = (view, page, rects, text)
        self._run_lookup(force=False)

    def show_gloss(self, term: str):
        g = self.db.gloss(term)
        if g:
            self.ctx = None
            self._req += 1
            self.btn_close.setVisible(True)
            self._render_saved(g)

    def _run_lookup(self, force: bool):
        if not self.ctx:
            g = self.db.gloss(self.result["term"]) if self.result else None
            if not g:
                return
            self.status.setText("Không có ngữ cảnh PDF để tra lại — mở bài và chọn lại thuật ngữ.")
            return
        view, page, rects, text = self.ctx
        term = library.clean_term(text)
        self._show_term_tools(True)
        self.btn_close.setVisible(True)
        self._req += 1
        req = self._req
        saved = self.db.gloss(term)
        if saved and not force:
            self._render_saved(saved)
            return
        self.note.setPlainText(saved["explanation"] if saved else "")
        self.status.setText(f"Đang tra <b>{E(term)}</b>…")
        self.view.setHtml(CSS + f"<h2>{E(term)}</h2><p class='muted'>Đang xử lý…</p>")
        paper = dict(view.paper)
        engine = self.settings.translator
        run_task(lambda prog: library.lookup_term(self.db, paper, page, rects, text, prog, engine),
                 on_progress=lambda s: req == self._req and self.status.setText(E(s)),
                 on_done=lambda r: req == self._req and self._lookup_done(r),
                 on_error=lambda e: req == self._req and self.status.setText(
                     f"<span style='color:#d9534f'>Lỗi: {E(e)}</span>"))

    def _lookup_done(self, res: dict):
        self.result = res
        self.status.setText("Xong. Kết quả đã lưu vào <b>Sổ thuật ngữ</b>.")
        self._render_result(res)
        self._autosave(res)

    def _autosave(self, res: dict):
        term = res.get("term")
        if not term:
            return
        cited = res.get("cited") or {}
        best = (cited.get("passages") or [None])[0]
        local = (res.get("local_passages") or [None])[0]
        wiki = res.get("wiki") or {}
        fields = dict(
            translation=res.get("translation", ""),
            expansion=(res["acronym"][1] if res.get("acronym") and res["acronym"][0].lower() == term.lower()
                       else (res["acronym"][0] if res.get("acronym") else "")),
            wiki=(wiki.get("extract_vi") or wiki.get("extract") or ""),
        )
        if best:
            fields.update(passage=best["text"], source_title=cited.get("title", ""),
                          source_paper_id=cited.get("paper_id"), source_page=best["page"])
        elif local and self.ctx:
            fields.update(passage=local["text"], source_title=self.ctx[0].paper.get("title", ""),
                          source_paper_id=self.ctx[0].paper["id"], source_page=local["page"])
        self.db.save_gloss(term, **fields)
        self.glossaryChanged.emit()

    def _passage_html(self, p: dict, pid: int | None, term: str, idx: int) -> str:
        self.passages.append(p["text"])
        link = f" <a href='open:{pid}:{p['page']}:{E(term)}'>Mở trang {p['page'] + 1} ↗</a>" if pid else \
            f" <span class='muted'>trang {p['page'] + 1}</span>"
        return (f"<div class='quote'>{E(p['text'])}</div>"
                f"<p class='muted'>{link} · <a href='tr:{idx}'>Dịch đoạn này</a></p>"
                f"<div class='vi' id='tr{idx}'></div>")

    def _render_result(self, res: dict, translations: dict | None = None):
        translations = translations or {}
        self.passages = []
        term = res.get("term", "")
        h = [CSS, f"<h2>{E(term)}</h2>"]
        if res.get("translation") and res["translation"].strip().lower() != term.strip().lower():
            h.append(f"<p><b>Nghĩa:</b> {E(res['translation'])}</p>")
        if res.get("acronym"):
            sf, lf = res["acronym"]
            h.append(f"<p><b>{E(sf)}</b> = <i>{E(lf)}</i></p>")
        cit = res.get("citation")
        cited = res.get("cited") or {}
        h.append("<h3>Trích dẫn gốc</h3>")
        if cit:
            how = {"link": "qua link trong PDF", "numeric": "theo số trích dẫn",
                   "author-year": "theo tác giả-năm"}.get(cit["method"], "")
            h.append(f"<p class='muted'>Tìm thấy <b>{E(cit['marker'])}</b> ({how}, trang {cit['page'] + 1})</p>")
            h.append(f"<div class='quote'>{E(cit['refs'][0])}</div>")
            if cited.get("title"):
                meta = " · ".join(str(x) for x in (cited.get("authors", "")[:80], cited.get("year") or "") if x)
                h.append(f"<p>📄 <b>{E(cited['title'])}</b><br><span class='muted'>{E(meta)}</span></p>")
            if cited.get("error"):
                h.append(f"<p class='err'>{E(cited['error'])}</p>")
                if cited.get("url"):
                    h.append(f"<p><a href='{E(cited['url'])}'>Mở trang bài báo</a></p>")
            if cited.get("passages"):
                h.append("<h3>Đoạn định nghĩa trong bài được cite</h3>")
                for p in cited["passages"]:
                    h.append(self._passage_html(p, cited.get("paper_id"), term, len(self.passages)))
            elif cited.get("paper_id"):
                h.append(f"<p class='muted'>Không thấy “{E(term)}” trong bài được cite. "
                         f"<a href='open:{cited['paper_id']}:0:'>Mở bài</a></p>")
        else:
            n = res.get("n_refs", 0)
            h.append("<p class='muted'>Không thấy trích dẫn đi kèm thuật ngữ này"
                     + (f" (bài có {n} mục tham khảo)." if n else " (không đọc được danh sách tham khảo).")
                     + "</p>")
        if res.get("local_passages"):
            h.append("<h3>Trong bài đang đọc</h3>")
            pid = self.ctx[0].paper["id"] if self.ctx else None
            for p in res["local_passages"]:
                h.append(self._passage_html(p, pid, term, len(self.passages)))
        w = res.get("wiki")
        if w:
            h.append(f"<h3>Wikipedia — {E(w['title'])}</h3>")
            h.append(f"<div class='vi'>{E(w.get('extract_vi') or w['extract'])}</div>")
            if w.get("url"):
                h.append(f"<p class='muted'><a href='{E(w['url'])}'>Xem trên Wikipedia</a></p>")
        for e in res.get("errors", []):
            h.append(f"<p class='err'>{E(e)}</p>")
        html_ = "".join(h)
        for idx, t in translations.items():
            html_ = html_.replace(f"<div class='vi' id='tr{idx}'></div>", f"<div class='vi'>🇻🇳 {E(t)}</div>")
        self.view.setHtml(html_)
        self._translations = translations

    def _render_saved(self, g: dict):
        self._show_term_tools(True)
        self.result = {"term": g["term"]}
        self.note.setPlainText(g["explanation"])
        self.passages = []
        self.status.setText("Lấy từ <b>Sổ thuật ngữ</b>. Bấm <b>Tra lại</b> để tra mới.")
        h = [CSS, f"<h2>{E(g['term'])}</h2>"]
        if g["translation"] and g["translation"].strip().lower() != g["term"].strip().lower():
            h.append(f"<p><b>Nghĩa:</b> {E(g['translation'])}</p>")
        if g["expansion"]:
            h.append(f"<p><b>Dạng đầy đủ / viết tắt:</b> <i>{E(g['expansion'])}</i></p>")
        if g["passage"]:
            h.append(f"<h3>Đoạn định nghĩa — {E(g['source_title'] or 'nguồn')}</h3>")
            h.append(self._passage_html({"text": g["passage"], "page": g["source_page"] or 0},
                                        g["source_paper_id"], g["term"], 0))
        if g["wiki"]:
            h.append(f"<h3>Wikipedia</h3><div class='vi'>{E(g['wiki'])}</div>")
        self.view.setHtml("".join(h))
        self._translations = {}
        self._saved = g

    def _save_note(self):
        if not self.result or not self.result.get("term"):
            return
        self.db.save_gloss(self.result["term"], explanation=self.note.toPlainText().strip())
        self.status.setText("Đã lưu ghi chú vào Sổ thuật ngữ.")
        self.glossaryChanged.emit()

    def _anchor(self, url: QUrl):
        s = url.toString()
        if s.startswith("open:"):
            _, pid, page, term = (s.split(":", 3) + ["", "", ""])[:4]
            if pid and pid != "None":
                self.openPaper.emit(int(pid), int(page or 0), QUrl.fromPercentEncoding(term.encode()))
        elif s.startswith("tr:"):
            idx = int(s[3:])
            if idx < len(self.passages):
                src = self.passages[idx]
                run_task(lambda p: translate.translate(src, self.db, self.settings.translator),
                         on_done=lambda t: self._passage_translated(idx, t),
                         on_error=lambda e: self.status.setText(E(e)))
        elif s.startswith("gloss:"):
            self.show_gloss(QUrl.fromPercentEncoding(s[6:].encode()))
        elif s.startswith("http"):
            QDesktopServices.openUrl(url)

    def _passage_translated(self, idx: int, t: str):
        tr = dict(getattr(self, "_translations", {}))
        tr[idx] = t
        if self.result and "citation" in self.result or (self.result and "local_passages" in self.result):
            self._render_result(self.result, tr)
        else:
            sb = self.view.verticalScrollBar().value()
            html_ = self.view.toHtml()
            self.view.setHtml(html_ + f"<p>🇻🇳 {E(t)}</p>")
            self.view.verticalScrollBar().setValue(sb)


# ===========================================================================
class NotesPanel(QWidget):
    """Ghi chú tự do cho bài đang mở (tự lưu) + danh sách highlight."""
    jump = Signal(int, list)
    edit = Signal(dict)
    removed = Signal(int)

    TEMPLATE = "\n\n\n".join(f"## {h}" for h in (
        "Tóm tắt", "Bài toán & đóng góp", "Phương pháp", "Kết quả (dataset · metric)", "Hạn chế",
        "Ý tưởng / câu hỏi của mình")) + "\n"

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.paper = None
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(600)
        self._save_timer.timeout.connect(self.flush)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        split = QSplitter(Qt.Vertical)
        lay.addWidget(split, 1)

        # --- ghi chú tự do ---
        top = QWidget()
        tv = QVBoxLayout(top)
        tv.setContentsMargins(0, 0, 0, 0)
        head = FlowLayout()
        title = _label("Ghi chú của bạn về bài này", h=True)
        title.setWordWrap(False)
        head.addWidget(title)
        self.btn_tpl = QPushButton("Chèn khung")
        self.btn_tpl.setToolTip("Chèn khung gợi ý: tóm tắt, đóng góp, phương pháp, kết quả, hạn chế, ý tưởng")
        self.btn_tpl.clicked.connect(self._insert_template)
        self.btn_preview = QPushButton("Xem")
        self.btn_preview.setCheckable(True)
        self.btn_preview.setToolTip("Xem trước dạng Markdown")
        self.btn_preview.toggled.connect(self._toggle_preview)
        head.addWidget(self.btn_tpl)
        head.addWidget(self.btn_preview)
        tv.addLayout(head)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Mở một bài báo rồi gõ ghi chú ở đây — tự động lưu.\n\n"
                                       "Hỗ trợ Markdown: # tiêu đề, - gạch đầu dòng, **đậm**…")
        self.editor.textChanged.connect(self._changed)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(True)
        self.preview.hide()
        tv.addWidget(self.editor, 1)
        tv.addWidget(self.preview, 1)
        self.saved = _label("", muted=True)
        tv.addWidget(self.saved)
        split.addWidget(top)

        # --- highlight ---
        bottom = QWidget()
        bv = QVBoxLayout(bottom)
        bv.setContentsMargins(0, 8, 0, 0)
        row = FlowLayout()
        title = _label("Highlight trong bài", h=True)
        title.setWordWrap(False)
        row.addWidget(title)
        exp = QPushButton("Xuất ra file .md")
        exp.setToolTip("Lưu ghi chú + toàn bộ highlight của bài này thành một file Markdown trên máy")
        exp.clicked.connect(self.export_md)
        row.addWidget(exp)
        bv.addLayout(row)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Lọc highlight…")
        self.filter.textChanged.connect(self.refresh)
        bv.addWidget(self.filter)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.itemClicked.connect(self._clicked)
        self.list.itemDoubleClicked.connect(lambda it: self.edit.emit(it.data(Qt.UserRole)))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        bv.addWidget(self.list, 1)
        self.empty = _label("Chưa có highlight. Bôi đen chữ trong PDF rồi bấm chấm màu (H) "
                            "hoặc “Ghi chú” (N) để ghi chú gắn vào đoạn đó.", muted=True)
        bv.addWidget(self.empty)
        split.addWidget(bottom)
        split.setSizes([520, 380])
        self._loading = False
        self._set_enabled(False)

    # ---- ghi chú tự do ----------------------------------------------------
    def _set_enabled(self, on: bool):
        for w in (self.editor, self.btn_tpl, self.btn_preview):
            w.setEnabled(on)

    def _changed(self):
        if self._loading or not self.paper:
            return
        self.saved.setText("Đang lưu…")
        self._save_timer.start()

    def flush(self):
        self._save_timer.stop()
        if self.paper and not self._loading:
            text = self.editor.toPlainText()
            self.db.update_paper(self.paper["id"], notes=text)
            self.paper = {**self.paper, "notes": text}
            self.saved.setText("Đã lưu ✓")

    def _insert_template(self):
        cur = self.editor.textCursor()
        if self.editor.toPlainText().strip():
            cur.movePosition(cur.MoveOperation.End)
            cur.insertText("\n\n" + self.TEMPLATE)
        else:
            cur.insertText(self.TEMPLATE)
        self.editor.setFocus()

    def _toggle_preview(self, on: bool):
        if on:
            self.preview.setMarkdown(self.editor.toPlainText() or "_Chưa có ghi chú._")
        self.preview.setVisible(on)
        self.editor.setVisible(not on)
        self.btn_preview.setText("Sửa" if on else "Xem")

    def set_paper(self, paper: dict | None):
        if self._save_timer.isActive():
            self.flush()
        fresh = self.db.paper(paper["id"]) if paper else None
        self.paper = fresh
        self._loading = True
        self.editor.setPlainText(fresh.get("notes", "") if fresh else "")
        self._loading = False
        self.saved.setText("")
        self._set_enabled(fresh is not None)
        if self.btn_preview.isChecked():
            self._toggle_preview(True)
        self.refresh()

    # ---- highlight ---------------------------------------------------------
    def refresh(self):
        self.list.clear()
        if not self.paper:
            self.empty.setVisible(True)
            return
        q = self.filter.text().lower().strip()
        rows = self.db.highlights(self.paper["id"])
        for h in rows:
            if q and q not in h["text"].lower() and q not in h["note"].lower():
                continue
            txt = h["text"] if len(h["text"]) < 220 else h["text"][:217] + "…"
            label = f"Tr. {h['page'] + 1} · {txt}"
            if h["note"]:
                label += f"\n📝 {h['note']}"
            it = QListWidgetItem(label)
            pm = QPixmap(6, 28)
            pm.fill(QColor(h["color"]))
            it.setIcon(QIcon(pm))
            it.setData(Qt.UserRole, h)
            self.list.addItem(it)
        self.empty.setVisible(not rows)

    def _clicked(self, it):
        h = it.data(Qt.UserRole)
        self.jump.emit(h["page"], h["rects"])

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            return
        h = it.data(Qt.UserRole)
        m = QMenu(self)
        m.addAction("Sửa ghi chú…", lambda: self.edit.emit(h))
        m.addAction("Xóa", lambda: (self.db.delete_highlight(h["id"]), self.removed.emit(h["id"])))
        m.exec(self.list.mapToGlobal(pos))

    def export_md(self):
        if not self.paper:
            return
        self.flush()
        p = self.paper
        path, _ = QFileDialog.getSaveFileName(self, "Xuất ghi chú ra file", f"{p['title'][:60] or 'notes'}.md",
                                              "Markdown (*.md)")
        if not path:
            return
        lines = [f"# {p['title']}", ""]
        if p["authors"]:
            lines.append(f"*{p['authors']}* ({p['year'] or ''})")
        lines.append("")
        if p.get("notes", "").strip():
            lines += ["## Ghi chú", "", p["notes"].strip(), ""]
        hls = self.db.highlights(p["id"])
        if hls:
            lines += ["## Highlight", ""]
        for h in hls:
            lines.append(f"> {h['text']}  ")
            lines.append(f"> — trang {h['page'] + 1}")
            if h["note"]:
                lines.append("")
                lines.append(h["note"])
            lines.append("")
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        self.saved.setText(f"Đã xuất: {path}")


# ===========================================================================
class GlossaryPanel(QWidget):
    """Sổ thuật ngữ: tra cứu, sửa, xóa."""
    openPaper = Signal(int, int, str)

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.current: dict | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm thuật ngữ…")
        self.search.textChanged.connect(self.refresh)
        lay.addWidget(self.search)
        split = QSplitter(Qt.Vertical)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._select)
        split.addWidget(self.list)
        form_w = QWidget()
        form = QFormLayout(form_w)
        form.setContentsMargins(0, 6, 0, 0)
        self.term = _label("", h=True)
        self.tr = QLineEdit()
        self.exp = QLineEdit()
        self.expl = QPlainTextEdit()
        self.expl.setPlaceholderText("Ghi chú / giải thích của bạn")
        self.passage = QTextBrowser()
        self.passage.setOpenLinks(False)
        self.passage.anchorClicked.connect(self._open)
        form.addRow(self.term)
        form.addRow("Nghĩa", self.tr)
        form.addRow("Đầy đủ", self.exp)
        form.addRow("Ghi chú", self.expl)
        form.addRow("Nguồn", self.passage)
        row = QHBoxLayout()
        save = QPushButton("Lưu")
        save.setProperty("primary", True)
        save.clicked.connect(self._save)
        delete = QPushButton("Xóa")
        delete.clicked.connect(self._delete)
        row.addStretch()
        row.addWidget(delete)
        row.addWidget(save)
        form.addRow(row)
        split.addWidget(form_w)
        split.setSizes([200, 400])
        lay.addWidget(split, 1)
        self.refresh()

    def refresh(self):
        keep = self.current["term"] if self.current else None
        self.list.blockSignals(True)
        self.list.clear()
        for g in self.db.glossary(self.search.text().strip()):
            it = QListWidgetItem(f"{g['term']}" + (f"  —  {g['translation']}" if g["translation"] else ""))
            it.setData(Qt.UserRole, g)
            self.list.addItem(it)
            if keep and g["term"] == keep:
                self.list.setCurrentItem(it)
        self.list.blockSignals(False)

    def _select(self, it, _prev=None):
        if not it:
            return
        g = self.db.gloss(it.data(Qt.UserRole)["term"])
        if not g:
            return
        self.current = g
        self.term.setText(g["term"])
        self.tr.setText(g["translation"])
        self.exp.setText(g["expansion"])
        self.expl.setPlainText(g["explanation"])
        h = [CSS]
        if g["passage"]:
            link = (f"<a href='open:{g['source_paper_id']}:{g['source_page'] or 0}'>"
                    f"{E(g['source_title'] or 'Mở nguồn')} — trang {(g['source_page'] or 0) + 1} ↗</a>"
                    if g["source_paper_id"] else E(g["source_title"]))
            h.append(f"<div class='quote'>{E(g['passage'])}</div><p class='muted'>{link}</p>")
        if g["wiki"]:
            h.append(f"<p class='muted'>Wikipedia:</p><div>{E(g['wiki'])}</div>")
        self.passage.setHtml("".join(h))

    def _open(self, url: QUrl):
        s = url.toString()
        if s.startswith("open:") and self.current:
            _, pid, page = s.split(":")[:3]
            self.openPaper.emit(int(pid), int(page), self.current["term"])

    def _save(self):
        if not self.current:
            return
        self.db.save_gloss(self.current["term"], translation=self.tr.text().strip(),
                           expansion=self.exp.text().strip(), explanation=self.expl.toPlainText().strip())
        self.refresh()

    def _delete(self):
        if self.current:
            self.db.delete_gloss(self.current["id"])
            self.current = None
            self.refresh()
