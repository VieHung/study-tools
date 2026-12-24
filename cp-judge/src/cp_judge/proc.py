"""Gọi chương trình ngoài (claude, g++, python, code…) đúng cách trên Linux / Windows và trong bản đóng gói.

File này giống hệt nhau ở Paper Reader, Quiz Judge và CP Judge (mỗi app đóng gói độc lập).
"""
from __future__ import annotations

import functools
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

WIN = sys.platform == "win32"
FROZEN = bool(getattr(sys, "frozen", False))          # chạy từ bản AppImage / .exe (PyInstaller)
# App GUI trên Windows: thiếu cờ này thì mỗi lần gọi g++/python lại nháy một cửa sổ console đen.
NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {}


def replace_file(tmp, dst) -> None:
    """os.replace, nhưng trên Windows thì thử lại ~1 giây: phần mềm diệt virus / tiến trình khác hay giữ file chốc lát."""
    for i in range(50 if WIN else 1):
        try:
            return os.replace(tmp, dst)
        except PermissionError:
            if not WIN or i == 49:
                raise
            time.sleep(0.02)


def bundle_dir() -> Path | None:
    """Thư mục dữ liệu kèm theo bản đóng gói (skill, đề/bài mẫu); None khi chạy từ mã nguồn."""
    return Path(sys._MEIPASS) if FROZEN else None


def base_data_dir() -> Path:
    if WIN:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def restore_env() -> None:
    """Bản đóng gói trên Linux chạy với LD_LIBRARY_PATH trỏ vào thư viện kèm theo. Chương trình con (g++, claude,
    trình duyệt…) mà thừa hưởng biến này sẽ nạp nhầm thư viện → trả lại giá trị gốc. Gọi ngay khi khởi động."""
    if not FROZEN or WIN:
        return
    orig = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if orig:
        os.environ["LD_LIBRARY_PATH"] = orig
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)
    os.environ.pop("ARGV0", None)                       # do AppImage đặt; làm zsh con hiểu sai tên lệnh


def forget_qt_env() -> None:
    """Gọi sau khi tạo QApplication: đường dẫn plugin Qt kèm theo chỉ dành cho app, không cho app Qt khác."""
    if FROZEN:
        for k in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "QML_IMPORT_PATH"):
            os.environ.pop(k, None)


def utf8_stdio() -> None:
    """Console / pipe trên Windows mặc định không phải UTF-8 → in tiếng Việt sẽ lỗi."""
    for s in (sys.stdout, sys.stderr):
        if s is not None and hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")


def tool_bin_dir(name: str) -> str:
    """Thư mục chứa lệnh dòng lệnh đi kèm app (`qj`, `cpj`) để thêm vào PATH của Claude."""
    here = Path(sys.executable).parent
    found = shutil.which(name, path=str(here)) or shutil.which(name)
    return str(Path(found).parent) if found else str(here)


def bundled_skills_dir() -> str | None:
    """Thư mục có .claude/skills/ kèm theo bản đóng gói — đưa cho Claude Code bằng --add-dir."""
    d = bundle_dir()
    d = d / "claude" if d else None
    return str(d) if d and d.is_dir() else None


def open_detached(argv: list[str]) -> None:
    """Mở chương trình khác (VS Code…) và để nó sống độc lập với app."""
    kw = NO_WINDOW if WIN else {"start_new_session": True}
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


@functools.lru_cache(maxsize=1)
def python_argv() -> tuple[str, ...]:
    """Lệnh chạy một file .py. Ưu tiên Python của máy; bản đóng gói không thấy Python thì dùng Python kèm trong nó."""
    if WIN and not FROZEN:
        return (sys.executable,)
    for name in (("python", "python3", "py") if WIN else ("python3",)):
        exe = shutil.which(name)
        if not exe:
            continue
        if not WIN:
            return (exe,)
        try:        # Windows: “python.exe” có thể chỉ là lối tắt mở Microsoft Store
            r = subprocess.run([exe, "-c", "print(7)"], capture_output=True, timeout=20, **NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if r.returncode == 0 and r.stdout.strip() == b"7":
            return (exe,)
    if FROZEN:
        cli = [p for p in Path(sys.executable).parent.glob("cpj*") if p.is_file()]
        if cli:
            return (str(cli[0]), "run-python")
    return (sys.executable if not FROZEN else "python3",)


def python_env() -> dict[str, str]:
    """Môi trường cho script Python con: luôn UTF-8; CPJ_RUN_PYTHON mở khoá `cpj run-python` (Python kèm app)."""
    return {**os.environ, "PYTHONUTF8": "1", "CPJ_RUN_PYTHON": "1"}
