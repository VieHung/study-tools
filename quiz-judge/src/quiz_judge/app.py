"""Điểm vào app desktop `quiz-judge`."""
from __future__ import annotations

import sys
from pathlib import Path


def main() -> None:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication

    from . import library, proc
    from .config import APP_NAME, Settings
    from .ui.mainwindow import MainWindow
    from .ui.theme import resolve_dark

    proc.restore_env()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    proc.forget_qt_env()
    app.setApplicationName("quiz-judge")  # -> WM_CLASS / app id, khớp file .desktop
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("quiz-judge")
    icon = Path(__file__).parent / "assets" / "icon.svg"
    if icon.is_file():
        app.setWindowIcon(QIcon(str(icon)))
    settings = Settings.load()
    library.seed_first_run()
    win = MainWindow(settings)

    def follow_system(_scheme=None):
        if settings.theme == "system":
            win.set_dark(resolve_dark("system"))

    try:
        app.styleHints().colorSchemeChanged.connect(follow_system)
    except AttributeError:
        pass
    win.show()
    sys.exit(app.exec())
