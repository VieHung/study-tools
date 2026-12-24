"""Giao diện sáng/tối tối giản dựa trên style Fusion."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

ARROW = (Path(__file__).resolve().parent.parent / "assets" / "down.svg").as_posix()

LIGHT = {
    "window": "#f6f6f4", "base": "#ffffff", "alt": "#f0f0ee", "text": "#1f2328",
    "muted": "#6b7078", "border": "#dcdcd8", "accent": "#2f6feb", "page_bg": "#e9e9e6",
    "button": "#ffffff", "hover": "#ececea",
}
DARK = {
    "window": "#1e1f22", "base": "#26272b", "alt": "#2b2d31", "text": "#e3e5e8",
    "muted": "#9aa0a8", "border": "#3a3c42", "accent": "#5b9dff", "page_bg": "#18191b",
    "button": "#2b2d31", "hover": "#34363c",
}


def system_is_dark() -> bool:
    try:
        return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except AttributeError:
        return False


def resolve_dark(theme: str) -> bool:
    return theme == "dark" or (theme == "system" and system_is_dark())


def apply_theme(app: QApplication, dark: bool) -> dict:
    c = DARK if dark else LIGHT
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(c["window"]))
    pal.setColor(QPalette.WindowText, QColor(c["text"]))
    pal.setColor(QPalette.Base, QColor(c["base"]))
    pal.setColor(QPalette.AlternateBase, QColor(c["alt"]))
    pal.setColor(QPalette.Text, QColor(c["text"]))
    pal.setColor(QPalette.Button, QColor(c["button"]))
    pal.setColor(QPalette.ButtonText, QColor(c["text"]))
    pal.setColor(QPalette.Highlight, QColor(c["accent"]))
    pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ToolTipBase, QColor(c["base"]))
    pal.setColor(QPalette.ToolTipText, QColor(c["text"]))
    pal.setColor(QPalette.PlaceholderText, QColor(c["muted"]))
    pal.setColor(QPalette.Link, QColor(c["accent"]))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(c["muted"]))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(f"""
        QWidget {{ font-size: 10pt; }}
        QMainWindow::separator {{ background: {c['window']}; width: 6px; height: 6px;
            border-left: 1px solid {c['border']}; }}
        QMainWindow::separator:hover {{ background: {c['accent']}; }}
        QToolBar {{ border: none; border-bottom: 1px solid {c['border']}; spacing: 4px; padding: 4px; }}
        QToolButton {{ border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; }}
        QToolButton:hover {{ background: {c['hover']}; border-color: {c['border']}; }}
        QToolButton:checked {{ background: {c['hover']}; border-color: {c['accent']}; }}
        QToolButton::menu-indicator {{ image: none; width: 0; }}
        QPushButton {{ border: 1px solid {c['border']}; border-radius: 6px; padding: 5px 12px;
                       background: {c['button']}; }}
        QPushButton:hover {{ background: {c['hover']}; }}
        QPushButton[primary="true"] {{ background: {c['accent']}; color: white; border-color: {c['accent']}; }}
        QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QComboBox, QSpinBox {{
            border: 1px solid {c['border']}; border-radius: 6px; padding: 4px 6px;
            background: {c['base']}; selection-background-color: {c['accent']}; }}
        QSpinBox::up-button, QSpinBox::down-button {{ subcontrol-origin: border; width: 0px; height: 0px;
            border: none; }}
        QComboBox::drop-down {{ border: none; width: 24px; }}
        QComboBox::down-arrow {{ image: url("{ARROW}"); width: 12px; height: 12px; }}
        QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {c['accent']}; }}
        QListWidget, QTreeWidget, QTableWidget, QTableView {{ border: 1px solid {c['border']};
            border-radius: 6px; background: {c['base']}; gridline-color: {c['border']}; }}
        QListWidget::item {{ padding: 6px 4px; border-bottom: 1px solid {c['alt']}; }}
        QListWidget::item:selected, QTreeWidget::item:selected {{ background: {c['accent']}; color: white; }}
        QHeaderView::section {{ background: {c['alt']}; border: none; border-right: 1px solid {c['border']};
            border-bottom: 1px solid {c['border']}; padding: 4px 6px; }}
        QTabWidget::pane {{ border: none; }}
        QTabBar::tab {{ padding: 6px 10px; border: none; border-bottom: 2px solid transparent;
            color: {c['muted']}; }}
        QTabBar::tab:selected {{ color: {c['text']}; border-bottom-color: {c['accent']}; }}
        QTabBar::tab:hover {{ color: {c['text']}; }}
        QDockWidget {{ titlebar-close-icon: none; }}
        QDockWidget::title {{ padding: 6px; background: {c['window']}; }}
        QScrollArea {{ border: none; }}
        QLabel[muted="true"] {{ color: {c['muted']}; }}
        QLabel[h="true"] {{ font-weight: 600; font-size: 11pt; }}
        QFrame#popup {{ background: {c['base']}; border: 1px solid {c['border']}; border-radius: 8px; }}
        QFrame#card {{ background: {c['base']}; border: 1px solid {c['border']}; border-radius: 8px; }}
        QStatusBar {{ color: {c['muted']}; }}
    """)
    return c
