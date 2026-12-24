import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")


@pytest.fixture(scope="session")
def qapp():
    """Một QApplication cho cả phiên: QtWebEngine crash nếu app bị huỷ rồi tạo lại."""
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
