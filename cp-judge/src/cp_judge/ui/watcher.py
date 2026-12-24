"""Theo dõi file lời giải của bài đang mở; phát `saved` sau mỗi lần lưu (có debounce).

VS Code (và nhiều editor) lưu kiểu atomic: ghi file tạm rồi đổi tên đè lên file cũ. Khi đó inode
đổi và QFileSystemWatcher mất dấu file, nên ta theo dõi cả thư mục cha và gắn lại file mỗi lần
có sự kiện. Chỉ phát signal khi chữ ký (mtime, size) của file thật sự đổi.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal


def _sig(p: Path) -> tuple[int, int] | None:
    try:
        st = p.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


class SolutionWatcher(QObject):
    saved = Signal(object)  # Path

    def __init__(self, debounce_ms: int = 300, parent: QObject | None = None):
        super().__init__(parent)
        self._fs = QFileSystemWatcher(self)
        self._fs.fileChanged.connect(self._poke)
        self._fs.directoryChanged.connect(self._poke)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(debounce_ms)
        self._timer.timeout.connect(self._fire)
        self._path: Path | None = None
        self._last: tuple[int, int] | None = None

    @property
    def path(self) -> Path | None:
        return self._path

    def watch(self, path: Path | None) -> None:
        for lst in (self._fs.files(), self._fs.directories()):
            if lst:
                self._fs.removePaths(lst)
        self._timer.stop()
        self._path = Path(path) if path else None
        if self._path is None:
            return
        self._last = _sig(self._path)
        if self._path.parent.is_dir():
            self._fs.addPath(str(self._path.parent))
        self._rearm()

    def _rearm(self) -> None:
        if self._path and self._path.exists() and str(self._path) not in self._fs.files():
            self._fs.addPath(str(self._path))

    def _poke(self, _changed: str) -> None:
        if self._path is None:
            return
        self._rearm()
        if _sig(self._path) != self._last:
            self._timer.start()

    def _fire(self) -> None:
        if self._path is None:
            return
        s = _sig(self._path)
        if s is None or s == self._last:
            return
        self._last = s
        self.saved.emit(self._path)
