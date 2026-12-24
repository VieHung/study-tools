"""Paper Reader — ứng dụng desktop đọc bài báo khoa học (IT/AI) cho người Việt."""


def main() -> None:
    import sys
    from pathlib import Path

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon
    from PySide6.QtWidgets import QApplication

    from . import proc
    from .config import APP_NAME, Settings, db_path
    from .db import Database
    from .ui.mainwindow import MainWindow
    from .ui.chat import enable_renderer_gc
    from .ui.theme import apply_theme, resolve_dark

    proc.restore_env()
    enable_renderer_gc()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    proc.forget_qt_env()
    app.setApplicationName("paper-reader")      # -> WM_CLASS / app id, khớp file .desktop
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("paper-reader")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "icon.svg")))
    settings = Settings.load()
    db = Database(db_path())
    apply_theme(app, resolve_dark(settings.theme))
    win = MainWindow(db, settings)

    def follow_system(_scheme=None):
        if settings.theme == "system":
            win.set_dark(resolve_dark("system"))

    try:
        app.styleHints().colorSchemeChanged.connect(follow_system)
    except AttributeError:
        pass
    win.show()
    for arg in sys.argv[1:]:
        if arg.lower().endswith(".pdf"):
            win.import_pdf(arg)
        elif arg.startswith(("http", "10.", "arXiv:", "arxiv:")):
            win.fetch_dialog(arg)
    sys.exit(app.exec())
