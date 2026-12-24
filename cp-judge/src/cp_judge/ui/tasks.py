"""Chạy hàm trong luồng nền và trả kết quả về luồng giao diện qua signal."""
from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)
    progress = Signal(str)


class Task(QRunnable):
    """fn(progress, *args) -> result. `progress(str)` gửi trạng thái về giao diện."""

    _alive: set["Task"] = set()

    def __init__(self, fn: Callable[..., Any], *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = _Signals()
        self.setAutoDelete(False)

    @Slot()
    def run(self) -> None:
        try:
            res = self.fn(self.signals.progress.emit, *self.args, **self.kwargs)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            msg = str(e) or e.__class__.__name__
            self.signals.failed.emit(msg)
        else:
            self.signals.done.emit(res)
        finally:
            Task._alive.discard(self)


def run_task(fn: Callable[..., Any], *args, on_done: Callable[[Any], None] | None = None,
             on_error: Callable[[str], None] | None = None,
             on_progress: Callable[[str], None] | None = None, **kwargs) -> Task:
    t = Task(fn, *args, **kwargs)
    if on_done:
        t.signals.done.connect(on_done)
    if on_error:
        t.signals.failed.connect(on_error)
    if on_progress:
        t.signals.progress.connect(on_progress)
    Task._alive.add(t)
    QThreadPool.globalInstance().start(t)
    return t
