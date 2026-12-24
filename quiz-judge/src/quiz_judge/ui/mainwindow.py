"""Cửa sổ chính: thư viện | tổng quan / làm bài / xem lại | lịch sử + Claude. Tự tải lại đề khi quiz.toml đổi."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLabel, QMainWindow, QMenu, QMessageBox,
                               QSizePolicy, QSplitter, QTabWidget, QToolButton, QWidget)

from .. import library
from ..config import APP_NAME, Settings
from ..library import Entry, library_root
from ..proc import open_detached
from .chat import ChatPanel
from .history import HistoryPanel
from .librarypanel import LibraryPanel
from .notes import NoteDialog, NotesPanel
from .quizview import QuizView
from .responsive import SidePanels, ToolbarOverflow, fit_side_widths, resize_to_screen, valid_widths
from .theme import apply_theme, resolve_dark
from .watcher import FileWatcher


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.entry: Entry | None = None
        self.dark = resolve_dark(settings.theme)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(420, 360)
        resize_to_screen(self, 1440, 880)

        self.library = LibraryPanel()
        self.view = QuizView()
        self.history = HistoryPanel()
        self.notes = NotesPanel()
        self.chat = ChatPanel(settings, lambda: self.entry, flush_notes=lambda: self.notes.flush())
        self.right = QTabWidget()
        self.right.addTab(self.history, "Lịch sử")
        self.right.addTab(self.notes, "Ghi chú")
        self.right.addTab(self.chat, "Hỏi AI")
        self.split = QSplitter(Qt.Horizontal)
        for w in (self.library, self.view, self.right):
            self.split.addWidget(w)
        self.split.setStretchFactor(1, 1)
        self.view.setMinimumWidth(200)
        self.split.setCollapsible(1, False)                 # khung làm bài không bao giờ bị ép về 0
        self.split.setSizes([300, 760, 400])
        self._side_w = dict(zip((0, 2), valid_widths(settings.side_widths)))     # độ rộng người dùng muốn
        self.split.splitterMoved.connect(self._side_dragged)
        self.panels = SidePanels(self, lambda i: self.split.sizes()[i] > 0, self._set_side, [0, 2],
                                 wide=1000, mid=700)
        self.setCentralWidget(self.split)

        self.watcher = FileWatcher(parent=self)
        self.watcher.saved.connect(lambda _p: self.refresh_current())
        self.notes_watcher = FileWatcher(parent=self)     # notes.md sửa bằng VS Code / Claude
        self.notes_watcher.saved.connect(lambda _p: self.notes.reload(self.entry))
        self.notes.focus_question.connect(self.focus_question)
        self.notes.edit_note.connect(self.edit_note)
        self.notes.delete_note.connect(self.delete_note)
        self.notes.ask_claude.connect(self.ask_about_question)
        self.notes.sheet_requested.connect(lambda: self.ask_claude(
            "Dùng skill qj-giai-thich (phần Tờ ôn tập) cho đề {slug}: viết thêm tờ ôn tập vào cuối notes.md của đề, "
            "không xoá hay sửa phần tôi đã viết."))
        self.view.bridge.note_requested.connect(self.edit_note)
        self.library.quiz_selected.connect(self.open_quiz)
        self.library.compose_requested.connect(self.compose_dialog)
        self.library.import_requested.connect(self.import_dialog)
        self.history.open_attempt.connect(self.open_attempt)
        self.history.delete_attempt.connect(self.delete_attempt)
        self.view.bridge.attempt_saved.connect(lambda _id: self._after_attempt())
        self.view.bridge.state_changed.connect(self._after_state)
        self.view.bridge.asked.connect(self.ask_about_question)
        self.view.bridge.started.connect(self._mode_changed)
        self.chat.finished.connect(self.refresh_current)

        self._build_toolbar()
        self.mode_label = QLabel("")
        self.statusBar().addPermanentWidget(self.mode_label)
        self._restore()
        self.set_dark(self.dark)
        self.library.reload()
        if self.library.current_slug() is None:
            self.library.select_first()
        if self.entry is None:
            self.view.set_entry(None)

    # ---- toolbar ------------------------------------------------------------------------
    def _act(self, text: str, slot, shortcut: str | None = None, tip: str | None = None) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setToolTip(tip + (f" ({shortcut})" if shortcut else ""))
        self.tb.addAction(a)
        return a

    def _menu_act(self, menu, text: str, slot) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(slot)
        if menu is not None:
            menu.addAction(a)
        return a

    def _menu_button(self, text: str, tip: str) -> tuple[QMenu, QAction]:
        btn = QToolButton()
        btn.setText(text + " ▾")
        btn.setToolTip(tip)
        btn.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(text, btn)
        btn.setMenu(m)
        return m, self.tb.addWidget(btn)

    def _build_toolbar(self) -> None:
        self.tb = self.addToolBar("Chính")
        self.tb.setObjectName("main-toolbar")
        self.tb.setMovable(False)
        self.quiz_actions = [
            self._act("Luyện tập", lambda: self._start("practice"), "F5", "Làm bài, chấm ngay từng câu"),
            self._act("Thi thử", lambda: self._start("exam"), "F6", "Tính giờ, nộp một lần như thi thật"),
            self._act("Làm lại câu sai", lambda: self._start("retry"), "F7", "Chỉ các câu sai ở lượt gần nhất"),
            self._act("Ôn tập", lambda: self._start("srs"), "F8",
                      "Ôn các câu đến hạn hôm nay (lặp lại ngắt quãng, hộp Leitner)"),
        ]
        self.pinned_action = self._act("📌 Đã ghim", self.show_pinned, "F9",
                                       "Trang các câu đã ghim của đề: đề, đáp án, ghi chú; luyện riêng các câu này")
        self.tb.addSeparator()
        self.quiz_actions += [
            self._act("Sửa đề", self.open_in_code, "Ctrl+E", "Mở quiz.toml trong VS Code — app tự tải lại khi lưu"),
            self._menu_act(None, "Mở thư mục đề", self.open_folder),
            self._menu_act(None, "Chấm lại lịch sử", self.regrade),
        ]
        more, w_more = self._menu_button("Thêm", "Mở thư mục đề, chấm lại lịch sử theo đáp án hiện tại, đổi thư mục thư viện")
        for a in self.quiz_actions[5:]:
            more.addAction(a)
        more.addSeparator()
        more.addAction(self._menu_act(None, "Đổi thư mục thư viện…", self.choose_library))
        self.tb.addSeparator()
        claude, w_claude = self._menu_button("Claude", "Claude soạn đề, giải thích, kiểm tra đáp án, tạo đề luyện")
        claude.addAction(self._menu_act(None, "Soạn đề từ file PDF/ảnh…", self.compose_dialog))
        claude.addSeparator()
        self.claude_actions = [
            self._menu_act(claude, "Giải thích đáp án cho đề này", lambda: self.ask_claude(
                "Dùng skill qj-giai-thich: viết giải thích cho các câu chưa có giải thích trong đề {slug}.")),
            self._menu_act(claude, "Kiểm tra đáp án (giải lại độc lập, gắn cờ câu nghi sai)", lambda: self.ask_claude(
                "Dùng skill qj-kiem-tra cho đề {slug}.")),
            self._menu_act(claude, "Tạo đề tương tự đề này", lambda: self.ask_claude(
                "Dùng skill qj-tao-de: tạo đề luyện mới tương tự đề {slug} (cùng chủ đề và tỉ lệ dạng câu, khác "
                "tình huống/số liệu); hỏi tôi nếu cần chọn.")),
            self._menu_act(claude, "Luyện câu hay sai (đề biến thể)", lambda: self.ask_claude(
                "Dùng skill qj-tao-de: tạo đề luyện từ các câu tôi hay sai trong đề {slug} (xem qj stats).")),
        ]
        claude.addSeparator()
        claude.addAction(self._menu_act(None, "Tạo đề theo chủ đề…", self.topic_dialog))
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        w_spacer = self.tb.addWidget(spacer)
        self.keys_label = QLabel("")
        w_keys = self.tb.addWidget(self.keys_label)
        self._act("◧", lambda: self.toggle_side(0), "Ctrl+B", "Ẩn/hiện cột trái — Thư viện")
        self._act("◨", lambda: self.toggle_side(2), "Ctrl+D", "Ẩn/hiện cột phải — Lịch sử / Ghi chú / Hỏi AI")
        a_theme = self._act("Sáng/Tối", self.toggle_theme, None, "Đổi giao diện sáng / tối")
        # số nhỏ = bị dồn vào “⋯” trước; Luyện tập và hai nút ẩn/hiện cột luôn hiện
        self.overflow = ToolbarOverflow(self.tb, [
            (w_keys, 1, False), (a_theme, 2, None), (w_more, 3, more), (self.quiz_actions[4], 4, None),
            (self.quiz_actions[2], 5, None), (self.pinned_action, 6, None), (self.quiz_actions[3], 7, None),
            (w_claude, 8, claude), (self.quiz_actions[1], 9, None)], before=w_spacer)
        self._sync_actions()

    def _sync_actions(self) -> None:
        has = self.entry is not None
        ok = has and self.entry.quiz is not None
        for i, a in enumerate(self.quiz_actions):   # 4 = Sửa đề, 5 = Mở thư mục: dùng được cả khi đề lỗi
            a.setEnabled(has if i in (4, 5) else ok)
        for a in self.claude_actions:
            a.setEnabled(ok)
        self.pinned_action.setEnabled(ok)

    # ---- Claude ---------------------------------------------------------------------------
    def ask_claude(self, template: str, extra: str = "", web_text: str = "") -> None:
        self.show_right(self.chat)
        self.chat.prefill_and_send(template.format(slug=self.entry.slug if self.entry else ""), extra, web_text)

    def compose_dialog(self) -> None:
        start = self.settings.sources()
        files, _ = QFileDialog.getOpenFileNames(
            self, "Chọn đề thi gốc cho Claude soạn", str(start if start.is_dir() else Path.home()),
            "Đề thi (*.pdf *.png *.jpg *.jpeg *.webp *.txt *.md);;Tất cả (*)")
        if not files:
            return
        self.settings.source_dir = str(Path(files[0]).parent)     # lần sau mở lại đúng chỗ này
        self.settings.save()
        note, ok = QInputDialog.getText(self, "Soạn đề từ file",
                                        "Ghi chú cho Claude (tuỳ chọn, vd: chỉ lấy phần trắc nghiệm, trang 1–10):")
        if not ok:
            return
        names = ", ".join(f"“{f}”" for f in files)
        self.ask_claude("Dùng skill qj-soan-de cho " + names + "." + (f" Ghi chú: {note.strip()}" if note.strip() else ""))

    def topic_dialog(self) -> None:
        topic, ok = QInputDialog.getText(self, "Tạo đề theo chủ đề",
                                         "Môn / chủ đề (vd: Mạng máy tính — TCP congestion control, 10 câu):")
        if ok and topic.strip():
            self.ask_claude(f"Dùng skill qj-tao-de: {topic.strip()}")

    def ask_about_question(self, qid: str) -> None:
        if self.entry is None:
            return
        ctx = self.view.question_context(qid)
        self.ask_claude(f"Giải thích giúp tôi câu {qid} của đề {{slug}}: vì sao đáp án như vậy, và nếu tôi sai thì "
                        f"sai ở đâu? (dùng skill qj-giai-thich nếu cần)", extra=ctx,
                        web_text="Giải thích giúp tôi câu này: vì sao đáp án như vậy, và nếu tôi trả lời sai thì "
                                 "sai ở đâu? Nếu bạn thấy đáp án trong đề sai thì nói rõ.")

    def choose_library(self) -> None:
        if os.environ.get("QJ_HOME"):
            QMessageBox.information(self, "Thư mục thư viện", "Đang dùng biến môi trường QJ_HOME = "
                                    + os.environ["QJ_HOME"] + " nên không đổi được ở đây.")
            return
        if self.view.busy:
            QMessageBox.information(self, "Đang làm bài", "Nộp hoặc thoát lượt đang làm trước khi đổi thư viện.")
            return
        cur = library_root()
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục thư viện", str(cur if cur.is_dir() else Path.home()))
        if not d:
            return
        self.settings.library_root = d
        self.settings.save()
        self.library.reload()
        self.open_quiz("")
        self.library.select_first()
        self.statusBar().showMessage(f"Thư viện: {d}", 8000)

    # ---- mở đề ------------------------------------------------------------------------------
    def open_quiz(self, slug: str) -> None:
        if self.view.busy and (self.entry is None or slug != self.entry.slug):
            r = QMessageBox.question(self, "Đang làm bài", "Bạn đang làm dở một lượt. Bỏ lượt này và mở đề khác?")
            if r != QMessageBox.Yes:
                self.library._fill(self.entry.slug if self.entry else None)
                return
        try:
            self.entry = library.get(slug)
        except KeyError:
            self.entry = None
        self.view.set_entry(self.entry)
        self.history.set_entry(self.entry)
        self.notes.set_entry(self.entry)
        self.notes_watcher.watch(self.entry.notes_file if self.entry else None)
        if self.library.current_slug() != slug:
            self.library._fill(slug)   # đồng bộ vùng chọn (im lặng, không mở lại đề)
        self.watcher.watch(self.entry.path if self.entry else None)
        self.chat.entry_changed()
        self._update_labels()
        self._sync_actions()

    def refresh_current(self) -> None:
        """Tải lại thư viện + đề đang mở (sau khi sửa quiz.toml / Claude / CLI)."""
        slug = self.entry.slug if self.entry else None
        self.library.reload(select=slug)
        if slug:
            try:
                self.entry = library.get(slug)
            except KeyError:
                self.entry = None
                self.view.set_entry(None)
            else:
                self.view.reload_entry(self.entry)
                if self.view.busy:
                    self.statusBar().showMessage("Đề vừa thay đổi — áp dụng cho lượt làm sau.", 6000)
            self.history.set_entry(self.entry)
            self.notes.reload(self.entry)
            self.watcher.watch(self.entry.path if self.entry else None)
            self.notes_watcher.watch(self.entry.notes_file if self.entry else None)
        elif self.library.current_slug() is None:
            self.library.select_first()
        self._update_labels()
        self._sync_actions()

    def _update_labels(self) -> None:
        self.overflow.schedule()
        e = self.entry
        if e is None:
            self.keys_label.setText("")
            self.setWindowTitle(APP_NAME)
            return
        self.setWindowTitle(f"{e.title} — {APP_NAME}")
        if e.quiz is None:
            self.keys_label.setText("<span style='color:#cf222e'>Đề lỗi</span>  ")
            return
        k = e.key_summary()
        n = sum(k.values())
        if k["claude"]:
            txt = f"Đáp án: <span style='color:#9a6700'>{k['claude']}/{n} chưa xác nhận</span>  "
        else:
            txt = f"Đáp án: <span style='color:#1a7f37'>đủ nguồn ({k['user']} đã xác nhận)</span>  "
        self.keys_label.setText(txt)

    # ---- làm bài -----------------------------------------------------------------------------
    def _start(self, mode: str) -> None:
        if self.entry is None or self.entry.quiz is None:
            return
        if self.view.busy:
            r = QMessageBox.question(self, "Đang làm bài", "Bỏ lượt đang làm dở và bắt đầu lượt mới?")
            if r != QMessageBox.Yes:
                return
        self.view.start(mode)

    def show_pinned(self) -> None:
        if self.entry is None or self.entry.quiz is None:
            return
        if self.view.busy:
            r = QMessageBox.question(self, "Đang làm bài", "Bỏ lượt đang làm dở để mở trang Câu đã ghim?")
            if r != QMessageBox.Yes:
                return
        self.view.show_pinned()

    def _mode_changed(self, mode: str) -> None:
        names = {"practice": "Đang luyện tập", "exam": "Đang thi thử", "retry": "Đang làm lại câu sai",
                 "srs": "Đang ôn tập", "pinned": "Đang luyện câu đã ghim"}
        self.mode_label.setText(names.get(mode, ""))

    def _after_attempt(self) -> None:
        self.mode_label.setText("")
        if self.entry:
            self.history.set_entry(self.entry)
            self.notes.refresh_list()
            self.library.reload(select=self.entry.slug)

    def _after_state(self) -> None:
        self._update_labels()
        self.notes.refresh_list()
        if self.entry:
            self.library.reload(select=self.entry.slug)

    # ---- ghi chú --------------------------------------------------------------------------------
    def edit_note(self, qid: str) -> None:
        e = self.entry
        if e is None or e.quiz is None:
            return
        try:
            q = e.quiz.question(qid)
        except KeyError:
            return
        from ..grading import key_text
        n = [x.id for x in e.quiz.questions].index(qid) + 1
        dlg = NoteDialog(f"Ghi chú — câu {n} ({qid})", q.text, key_text(q),
                         (e.qnotes().get(qid) or {}).get("text", ""), self)
        if dlg.exec():
            e.set_qnote(qid, dlg.text())
            self.view.refresh_item(qid)
            self.notes.refresh_list()

    def delete_note(self, qid: str) -> None:
        if self.entry is None:
            return
        if QMessageBox.question(self, "Xoá ghi chú", f"Xoá ghi chú của câu {qid}?") != QMessageBox.Yes:
            return
        self.entry.set_qnote(qid, "")
        self.view.refresh_item(qid)
        self.notes.refresh_list()

    def focus_question(self, qid: str) -> None:
        """Nhảy tới câu: nếu câu đang hiện trên trang thì cuộn tới; không thì mở lượt gần nhất có câu đó."""
        def done(found: bool):
            if found or self.entry is None or self.view.busy:
                if not found and self.view.busy:
                    self.statusBar().showMessage("Câu này không có trong lượt đang làm.", 4000)
                return
            for a in reversed(self.entry.attempts()):
                if a.get("result") and qid in a.get("qids", []):
                    self.view.show_review(a)
                    QTimer.singleShot(350, lambda: self.view.focus(qid))
                    return
            self.statusBar().showMessage("Câu này chưa có trong lượt làm nào — bấm Luyện tập để làm.", 5000)
        self.view.focus(qid, done)

    def open_attempt(self, aid: str) -> None:
        if self.entry is None or self.entry.quiz is None:
            return
        if self.view.busy:
            r = QMessageBox.question(self, "Đang làm bài", "Bỏ lượt đang làm dở để xem lại lượt cũ?")
            if r != QMessageBox.Yes:
                return
        try:
            self.view.show_review(self.entry.attempt(aid))
        except (OSError, ValueError) as ex:
            QMessageBox.warning(self, APP_NAME, f"Không đọc được lượt làm: {ex}")

    def delete_attempt(self, aid: str) -> None:
        if self.entry is None:
            return
        if QMessageBox.question(self, "Xoá lượt làm", "Xoá lượt làm này khỏi lịch sử?") != QMessageBox.Yes:
            return
        self.entry.delete_attempt(aid)
        if self.view.review_attempt and self.view.review_attempt.get("id") == aid:
            self.view.show_overview()
        self._after_attempt()

    def regrade(self) -> None:
        if self.entry is None or self.entry.quiz is None:
            return
        n = library.regrade(self.entry)
        self.statusBar().showMessage(f"Đã chấm lại {n} lượt theo đáp án hiện tại.", 5000)
        self.refresh_current()

    # ---- file ------------------------------------------------------------------------------
    def open_in_code(self) -> None:
        if self.entry is None:
            return
        exe = shutil.which("code")
        if not exe:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.entry.path)))
            return
        open_detached([exe, str(self.entry.dir), str(self.entry.path)])

    def open_folder(self) -> None:
        if self.entry is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.entry.dir)))

    def import_dialog(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Nhập đề", str(Path.home()),
                                           "Đề (*.gift *.txt *.json *.toml);;Tất cả (*)")
        if not f:
            return
        path = Path(f)
        try:
            raw, warns, img_dir = library.read_source(path)
        except Exception as ex:  # noqa: BLE001
            QMessageBox.warning(self, "Nhập đề", f"Không đọc được file:\n{ex}")
            return
        slug, ok = QInputDialog.getText(self, "Nhập đề", "Tên thư mục đề (slug):",
                                        text=library.slugify(str(raw.get("title") or path.stem)))
        if not ok or not slug.strip():
            return
        try:
            e = library.create(slug.strip(), raw, images_from=img_dir)
        except ValueError as ex:
            QMessageBox.warning(self, "Nhập đề", str(ex))
            return
        msg = f"Đã nhập {len(e.quiz.questions)} câu vào “{e.slug}”."
        if warns:
            msg += "\n\nCảnh báo:\n" + "\n".join(f"- {w}" for w in warns[:20])
        QMessageBox.information(self, "Nhập đề", msg)
        self.library.reload(select=e.slug)
        self.open_quiz(e.slug)

    # ---- giao diện ------------------------------------------------------------------------------
    def set_dark(self, dark: bool) -> None:
        self.dark = dark
        apply_theme(QApplication.instance(), dark)
        self.view.set_dark(dark)
        self.chat.set_dark(dark)
        self.notes.set_dark(dark)

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.dark else "dark"
        self.settings.save()
        self.set_dark(not self.dark)

    def toggle_side(self, idx: int) -> None:
        """Gập / mở cột trái (0) hoặc phải (2) theo ý người dùng."""
        self._set_side(idx, self.split.sizes()[idx] == 0)
        self.panels.user_toggled(idx)

    def show_right(self, widget: QWidget) -> None:
        """Mở cột phải (nếu đang gập) và chuyển tới tab `widget`."""
        if self.split.sizes()[2] == 0:
            self.toggle_side(2)
        self.right.setCurrentWidget(widget)

    def _set_side(self, idx: int, on: bool) -> None:
        """Gập / mở một cột của splitter, nhớ độ rộng cũ."""
        opened = {i for i in (0, 2) if self.split.sizes()[i] > 0}
        if on != (idx in opened):
            self._fit_sides(opened ^ {idx})

    def _side_dragged(self, *_):
        """Người dùng kéo vạch chia → nhớ độ rộng mới."""
        for i in (0, 2):
            if self.split.sizes()[i] > 100:
                self._side_w[i] = self.split.sizes()[i]

    def _fit_sides(self, opened: set[int] | None = None) -> None:
        sizes = self.split.sizes()
        if opened is None:
            opened = {i for i in (0, 2) if sizes[i] > 0}
        total = sum(sizes) or self.width()
        w = fit_side_widths(total, {i: self._side_w[i] for i in opened})
        left, right = w.get(0, 0), w.get(2, 0)
        self.split.setSizes([left, max(0, total - left - right), right])

    def showEvent(self, ev):  # noqa: N802
        super().showEvent(ev)
        QTimer.singleShot(0, self, self._fit_sides)       # lần bố trí đầu của Qt chưa theo độ rộng đã lưu

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self.panels.resized(ev.size().width())
        self._fit_sides()

    def _restore(self) -> None:
        s = self.settings
        if s.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(s.window_geometry.encode()))
        if s.window_state:
            self.split.restoreState(QByteArray.fromBase64(s.window_state.encode()))

    def closeEvent(self, ev):  # noqa: N802
        if self.view.busy:
            r = QMessageBox.question(self, "Đang làm bài", "Bạn đang làm dở một lượt. Thoát và bỏ lượt này?")
            if r != QMessageBox.Yes:
                ev.ignore()
                return
        self.notes.flush()
        if self.chat.proc is not None:
            self.chat.proc.kill()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.panels.restore_for_save()
        self.settings.side_widths = [self._side_w[0], self._side_w[2]]
        self.settings.window_state = bytes(self.split.saveState().toBase64()).decode()
        self.settings.save()
        super().closeEvent(ev)
