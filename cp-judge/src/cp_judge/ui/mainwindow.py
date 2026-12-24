"""Cửa sổ chính: thư viện | đề/lý thuyết/test | kết quả chấm (+ Claude). Theo dõi file và tự chấm."""
from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QLabel, QMainWindow, QMessageBox,
                               QSizePolicy, QSplitter, QTabWidget, QWidget)

from .. import judge as _judge
from .. import library, problem, verify
from ..config import APP_NAME, Settings
from ..fetch import FetchError
from ..problem import Problem, library_root
from ..proc import open_detached
from .chat import ChatPanel
from .library import LibraryPanel
from .problemview import ProblemView, level_text
from .responsive import ToolbarOverflow, resize_to_screen
from .results import ResultsPanel
from .tasks import run_task
from .theme import apply_theme, resolve_dark
from .watcher import SolutionWatcher


class _Bridge(QObject):
    test_done = Signal(int, object)  # (thế hệ, TestVerdict) — phát từ luồng nền


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.p: Problem | None = None
        self.dark = resolve_dark(settings.theme)
        self._gen = 0
        self._cancel: threading.Event | None = None
        self.last_report = None
        self.setWindowTitle(APP_NAME)
        resize_to_screen(self, 1400, 860)

        self.library = LibraryPanel()
        self.view = ProblemView()
        self.results = ResultsPanel()
        self.right = QTabWidget()
        self.right.addTab(self.results, "Kết quả")
        self.chat = ChatPanel(settings, self.current_problem, lambda: self.last_report)
        self.chat.finished.connect(self.refresh_current)
        self.right.addTab(self.chat, "Hỏi AI")
        self.theme_hooks = [self.chat.set_dark]
        self.split = QSplitter(Qt.Horizontal)
        for w in (self.library, self.view, self.right):
            self.split.addWidget(w)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([280, 700, 420])
        self.setCentralWidget(self.split)

        self.watcher = SolutionWatcher(parent=self)
        self.watcher.saved.connect(lambda _p: self.rejudge())
        self.bridge = _Bridge()
        self.bridge.test_done.connect(self._on_test)

        self.library.problem_selected.connect(self.open_problem)
        self.library.clone_requested.connect(self.clone_dialog)
        self.library.paste_requested.connect(self.paste_dialog)
        self._build_toolbar()
        self.watch_label = QLabel("")
        self.watch_label.setMinimumWidth(1)      # đường dẫn dài không được ép cửa sổ rộng ra
        self.statusBar().addPermanentWidget(self.watch_label)

        self._restore()
        self.set_dark(self.dark)
        self.library.reload()
        if self.library.list.count() and self.library.current_slug() is None:
            self.library.list.setCurrentRow(0)
        if self.p is None:
            self.view.set_problem(None)

    # ---- toolbar ------------------------------------------------------------
    def _act(self, text: str, slot, shortcut: str | None = None, tip: str | None = None) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(QKeySequence(shortcut))
        if tip:
            a.setToolTip(tip + (f" ({shortcut})" if shortcut else ""))
        self.tb.addAction(a)
        return a

    def _build_toolbar(self) -> None:
        self.tb = self.addToolBar("Chính")
        self.tb.setObjectName("main-toolbar")
        self.tb.setMovable(False)
        self.problem_actions = [
            self._act("Mở trong VS Code", self.open_in_code, "Ctrl+E", "Mở thư mục bài và file lời giải"),
            self._act("Chấm lại", self.rejudge, "F5", "Biên dịch và chạy lại toàn bộ test"),
            self._act("Đổi file lời giải…", self.change_solution, None,
                      "Chọn file .cpp khác (vd lời giải đã viết từ trước)"),
            self._act("Đánh dấu AC trên judge gốc", self.mark_ac, None,
                      "Lời giải hiện tại đã AC trên VNOJ/Codeforces… → dùng làm lời giải chuẩn để sinh test"),
        ]
        self.tb.addSeparator()
        self.claude_actions = [
            self._act("Sinh test", lambda: self.ask_claude(
                "Dùng skill cpj-sinh-test cho bài {slug}."), None,
                "Claude viết sol + brute + generator, kiểm chứng (≥200 test) rồi sinh test"),
            self._act("Viết lý thuyết", lambda: self.ask_claude(
                "Dùng skill cpj-ly-thuyet cho bài {slug}."), None,
                "Claude viết theory.md: ý tưởng, độ phức tạp, lỗi hay gặp, liên hệ slide môn học (nếu có)"),
            self._act("Tạo bài tương tự", lambda: self.ask_claude(
                "Dùng skill cpj-tao-bai: tạo bài mới cùng chủ đề với {slug}, khác ý tưởng; "
                "hỏi tôi nếu cần chọn."), None, "Claude soạn bài mới cùng chủ đề (có kiểm chứng)"),
        ]
        a_find = self._act("Tìm bài theo chủ đề…", self.find_problems_dialog, None,
                  "Claude tìm bài trên VNOJ / Codeforces / AtCoder rồi clone bài bạn chọn")
        self.tb.addSeparator()
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        w_spacer = self.tb.addWidget(spacer)
        self.level_label = QLabel("")
        self.tb.addWidget(self.level_label)
        a_lib = self._act("Thư viện…", self.choose_library, None, "Đổi thư mục chứa các bài")
        a_theme = self._act("Sáng/Tối", self.toggle_theme, None, "Đổi giao diện sáng / tối")
        pa, ca = self.problem_actions, self.claude_actions
        # số nhỏ = bị dồn vào “⋯” trước; Mở trong VS Code, Chấm lại và mức kiểm chứng luôn hiện
        self.overflow = ToolbarOverflow(self.tb, [(a_theme, 1, None), (a_lib, 2, None), (pa[3], 3, None),
                                                  (pa[2], 4, None), (a_find, 5, None), (ca[2], 6, None),
                                                  (ca[1], 7, None), (ca[0], 8, None)], before=w_spacer)
        self._sync_actions()

    def _sync_actions(self) -> None:
        for a in self.problem_actions + self.claude_actions:
            a.setEnabled(self.p is not None)

    def ask_claude(self, template: str) -> None:
        if self.p is None:
            return
        self.right.setCurrentWidget(self.chat)
        self.chat.prefill_and_send(template.format(slug=self.p.slug))

    def find_problems_dialog(self) -> None:
        topic, ok = QInputDialog.getText(self, "Tìm bài theo chủ đề",
                                         "Chủ đề (vd: nhánh cận, QHĐ bitmask, segment tree):")
        if ok and topic.strip():
            self.right.setCurrentWidget(self.chat)
            self.chat.prefill_and_send(f"Dùng skill cpj-tim-bai: {topic.strip()}")

    def choose_library(self) -> None:
        if os.environ.get("CPJ_HOME"):
            QMessageBox.information(self, "Thư mục thư viện", "Đang dùng biến môi trường CPJ_HOME = "
                                    + os.environ["CPJ_HOME"] + " nên không đổi được ở đây.")
            return
        cur = library_root()
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục thư viện", str(cur if cur.is_dir() else Path.home()))
        if not d:
            return
        self.settings.library_root = d
        self.settings.save()
        self.open_problem("")
        self.library.reload()
        if self.library.list.count():
            self.library.list.setCurrentRow(0)
        self.statusBar().showMessage(f"Thư viện: {d}", 8000)

    # ---- mở bài ---------------------------------------------------------------
    def current_problem(self) -> Problem | None:
        return self.p

    def open_problem(self, slug: str) -> None:
        try:
            self.p = problem.get(slug)
        except KeyError:
            self.p = None
        self._cancel_running()
        self.view.set_problem(self.p)
        self.results.reset(self.p)
        self.watcher.watch(self.p.solution_path() if self.p else None)
        self._sync_actions()
        self._update_labels()
        self.last_report = None
        self.chat.problem_changed()
        if self.p and self.p.tests():
            self.rejudge()

    def refresh_current(self) -> None:
        """Tải lại thư viện + bài đang mở (sau khi Claude/CLI sửa file)."""
        slug = self.p.slug if self.p else None
        self.library.reload(select=slug)
        if slug:
            try:
                self.p = problem.get(slug)
            except KeyError:
                self.p = None
            self.view.set_problem(self.p)
            self.watcher.watch(self.p.solution_path() if self.p else None)
            self._update_labels()

    def _update_labels(self) -> None:
        self.overflow.schedule()      # nhãn mức kiểm chứng đổi độ rộng
        if self.p is None:
            self.level_label.setText("")
            self.watch_label.setText("")
            self.setWindowTitle(APP_NAME)
            return
        txt, cls = level_text(self.p)
        color = "#1a7f37" if cls == "ok" else "#9a6700"
        self.level_label.setText(f"Test: <span style='color:{color}'>{txt}</span>  ")
        self.watch_label.setText(f"Theo dõi: {self.p.solution_path()}")
        self.setWindowTitle(f"{self.p.title} — {APP_NAME}")

    # ---- chấm ---------------------------------------------------------------
    def _cancel_running(self) -> None:
        if self._cancel is not None:
            self._cancel.set()
        self._gen += 1

    def rejudge(self) -> None:
        if self.p is None:
            return
        self._cancel_running()
        gen = self._gen
        cancel = self._cancel = threading.Event()
        p = problem.get(self.p.slug)  # đọc lại problem.toml (CLI/Claude có thể vừa sửa)
        self.p = p
        outputs: dict[str, bytes] = {}
        self.results.start(p)

        def work(_progress):
            return _judge.judge(p, cancel=cancel, outputs=outputs,
                                on_test=lambda v: self.bridge.test_done.emit(gen, v))

        def done(rep):
            if gen != self._gen:
                return
            self.last_report = rep
            self.results.show_report(rep, outputs)
            old = self.library.current_slug()
            self.library.reload(select=old)
            self.statusBar().showMessage(f"{p.slug}: {rep.verdict}", 5000)

        run_task(work, on_done=done,
                 on_error=lambda m: QMessageBox.warning(self, "Lỗi khi chấm", m))

    def _on_test(self, gen: int, v) -> None:
        if gen == self._gen:
            self.results.add_test(v)

    # ---- hành động ------------------------------------------------------------
    def open_in_code(self) -> None:
        if self.p is None:
            return
        exe = shutil.which("code")
        if not exe:
            QMessageBox.information(self, "Không thấy VS Code", "Không tìm thấy lệnh `code` trong PATH.")
            return
        sol = self.p.solution_path()
        open_detached([exe, str(self.p.dir), str(sol)])

    def change_solution(self) -> None:
        if self.p is None:
            return
        f, _ = QFileDialog.getOpenFileName(self, "Chọn file lời giải", str(self.p.solution_path().parent),
                                           "C++ (*.cpp *.cc *.cxx);;Tất cả (*)")
        if not f:
            return
        self.p = problem.update(self.p.dir, solution=str(Path(f).resolve()))
        self.watcher.watch(self.p.solution_path())
        self._update_labels()
        self.rejudge()

    def mark_ac(self) -> None:
        if self.p is None:
            return
        sol = self.p.solution_path()
        if not sol.is_file():
            QMessageBox.warning(self, "Thiếu file", f"Không có file {sol}")
            return
        ok = QMessageBox.question(
            self, "Đánh dấu AC trên judge gốc",
            f"Xác nhận {sol.name} đã được chấm AC trên judge gốc ({self.p.source})?\n\n"
            "File sẽ được chép thành gen/sol.cpp và dùng làm lời giải chuẩn để sinh test.")
        if ok != QMessageBox.Yes:
            return
        verify.mark_user_ac(self.p, sol)
        self.refresh_current()

    def clone_dialog(self, url: str = "") -> None:
        if not url:
            url, ok = QInputDialog.getText(self, "Clone bài", "Dán link bài (VNOJ / Codeforces / AtCoder):")
            if not ok or not url.strip():
                return
        url = url.strip()
        self.statusBar().showMessage(f"Đang tải {url}…")

        def done(p):
            self.statusBar().showMessage(f"Đã clone {p.slug}", 5000)
            self.library.reload(select=p.slug)
            self.open_problem(p.slug)

        def failed(msg):
            self.statusBar().clearMessage()
            box = QMessageBox(QMessageBox.Warning, "Không clone được", msg, parent=self)
            pick = box.addButton("Chọn file HTML đã lưu…", QMessageBox.ActionRole)
            box.addButton(QMessageBox.Close)
            box.exec()
            if box.clickedButton() is pick:
                f, _ = QFileDialog.getOpenFileName(self, "File HTML đã lưu từ trình duyệt", str(Path.home()),
                                                   "HTML (*.html *.htm)")
                if f:
                    try:
                        done(library.clone(url, html=Path(f).read_text(encoding="utf-8", errors="replace")))
                    except (FetchError, OSError) as e:
                        QMessageBox.warning(self, "Không clone được", str(e))

        run_task(lambda _pr: library.clone(url), on_done=done, on_error=failed)

    def paste_dialog(self) -> None:
        title, ok = QInputDialog.getText(self, "Bài dán tay", "Tên bài:")
        if not ok or not title.strip():
            return
        slug = problem.slugify("pasted", title)
        root = problem.library_root()
        if (root / slug / "problem.toml").exists():
            QMessageBox.information(self, "Đã có", f"Bài {slug} đã tồn tại.")
            self.library.reload(select=slug)
            return
        p = problem.create(root, slug, title.strip(), "pasted")
        (p.dir / "statement.md").write_text(
            f"# {p.title}\n\n(Dán đề vào đây. Test mẫu: tests/sample-01.in / sample-01.out)\n", encoding="utf-8")
        self.library.reload(select=slug)
        self.open_problem(slug)
        exe = shutil.which("code")
        if exe:
            open_detached([exe, str(p.dir), str(p.dir / "statement.md")])

    # ---- giao diện ------------------------------------------------------------
    def set_dark(self, dark: bool) -> None:
        self.dark = dark
        apply_theme(QApplication.instance(), dark)
        self.view.set_dark(dark)
        for hook in getattr(self, "theme_hooks", []):
            hook(dark)

    def toggle_theme(self) -> None:
        self.settings.theme = "light" if self.dark else "dark"
        self.settings.save()
        self.set_dark(not self.dark)

    def _restore(self) -> None:
        s = self.settings
        if s.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(s.window_geometry.encode()))
        if s.window_state:
            self.split.restoreState(QByteArray.fromBase64(s.window_state.encode()))

    def closeEvent(self, ev):  # noqa: N802
        self._cancel_running()
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        self.settings.window_state = bytes(self.split.saveState().toBase64()).decode()
        self.settings.save()
        super().closeEvent(ev)
