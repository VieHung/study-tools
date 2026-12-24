import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication  # noqa: E402

from cp_judge.ui.watcher import SolutionWatcher  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QCoreApplication.instance() or QCoreApplication([])


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def atomic_write(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    for _ in range(50):          # Windows: phần mềm diệt virus có thể đang giữ file trong chốc lát, editor cũng thử lại
        try:
            return os.replace(tmp, path)
        except PermissionError:
            time.sleep(0.02)
    os.replace(tmp, path)


@pytest.fixture
def setup(app, tmp_path):
    a = tmp_path / "a.cpp"
    a.write_text("0")
    w = SolutionWatcher(debounce_ms=300)
    got = []
    w.saved.connect(got.append)
    return w, a, got


def test_watch_plain_write(app, setup):
    w, a, got = setup
    w.watch(a)
    pump(app, 0.1)
    a.write_text("1")
    pump(app, 1.0)
    assert got == [a]


def test_watch_atomic_replace_repeated(app, setup):
    w, a, got = setup
    w.watch(a)
    pump(app, 0.1)
    for i in range(3):
        atomic_write(a, f"v{i}")
        pump(app, 0.6)
    assert len(got) == 3


def test_debounce(app, setup):
    w, a, got = setup
    w.watch(a)
    pump(app, 0.1)
    for i in range(5):
        a.write_text(f"x{i}" * (i + 1))
        pump(app, 0.02)
    pump(app, 0.8)
    assert len(got) == 1


def test_switch_problem(app, setup, tmp_path):
    w, a, got = setup
    b = tmp_path / "b.cpp"
    b.write_text("b")
    w.watch(a)
    w.watch(b)
    pump(app, 0.1)
    a.write_text("changed")
    pump(app, 0.8)
    assert got == []
    b.write_text("changed")
    pump(app, 0.8)
    assert got == [b]


def test_file_created_later(app, setup, tmp_path):
    w, _, got = setup
    c = tmp_path / "later.cpp"
    w.watch(c)
    pump(app, 0.1)
    c.write_text("new")
    pump(app, 0.8)
    assert got == [c]


def test_unwatch(app, setup):
    w, a, got = setup
    w.watch(a)
    w.watch(None)
    a.write_text("z")
    pump(app, 0.8)
    assert got == []
