"""Dựng cửa sổ chính (offscreen), mở bài, mô phỏng VS Code lưu file → bảng kết quả tự cập nhật AC."""
import os
import shutil
import time
from pathlib import Path

import pytest

from cp_judge.proc import replace_file

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")

FIX = Path(__file__).parent / "fixtures"
AC = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){long long a,b;cin>>a>>b;cout<<a+b;}"


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    return QApplication.instance() or QApplication([])


def pump(app, cond, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_open_and_autojudge_on_atomic_save(qapp, tmp_lib, tmp_path):
    from cp_judge.config import Settings
    from cp_judge.ui.mainwindow import MainWindow
    shutil.copytree(FIX / "aplusb", tmp_lib / "aplusb")
    (tmp_lib / "aplusb" / "main.cpp").write_text("int main(){}")
    w = MainWindow(Settings())
    w.show()
    w.open_problem("aplusb")
    assert pump(qapp, lambda: w.results.verdict.text().startswith("WA"))
    sol = tmp_lib / "aplusb" / "main.cpp"
    tmp = sol.with_name("main.cpp.tmp")
    tmp.write_text(AC)
    replace_file(tmp, sol)  # kiểu lưu của VS Code
    assert pump(qapp, lambda: w.results.verdict.text().startswith("AC"))
    assert w.results.table.rowCount() == 3
    assert w.library.problems[0].status == "ac"
    shot = os.environ.get("CPJ_SHOT")
    if shot:
        pump(qapp, lambda: False, timeout=2)
        w.grab().save(shot)
    w.close()
