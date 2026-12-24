"""So sánh output: tokens (mặc định), exact, float:<eps>, hoặc checker.py riêng."""
from __future__ import annotations

import math
import subprocess
import tempfile
from pathlib import Path

from .proc import NO_WINDOW, python_argv, python_env
from .problem import Problem, TestCase


def _short(b: bytes, n: int = 60) -> str:
    s = b.decode("utf-8", "replace")
    return s if len(s) <= n else s[:n] + "…"


def _cmp_tokens(exp: list[bytes], got: list[bytes], eq) -> tuple[bool, str]:
    for i, (a, b) in enumerate(zip(exp, got), 1):
        if not eq(a, b):
            return False, f"token {i}: mong đợi '{_short(a)}', nhận '{_short(b)}'"
    if len(got) < len(exp):
        return False, f"thiếu output: mong đợi {len(exp)} token, nhận {len(got)}"
    if len(got) > len(exp):
        return False, f"thừa output: mong đợi {len(exp)} token, nhận {len(got)}"
    return True, "ok"


def _float_eq(eps: float):
    def eq(a: bytes, b: bytes) -> bool:
        if a == b:
            return True
        try:
            x, y = float(a), float(b)
        except ValueError:
            return False
        if math.isnan(x) or math.isnan(y):
            return False
        return abs(x - y) <= eps * max(1.0, abs(x))
    return eq


def _lines(b: bytes) -> list[bytes]:
    lines = [ln.rstrip() for ln in b.replace(b"\r\n", b"\n").split(b"\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def compare(expected: bytes, got: bytes, mode: str) -> tuple[bool, str]:
    if mode == "exact":
        e, g = _lines(expected), _lines(got)
        for i, (a, b) in enumerate(zip(e, g), 1):
            if a != b:
                return False, f"dòng {i}: mong đợi '{_short(a)}', nhận '{_short(b)}'"
        if len(e) != len(g):
            return False, f"số dòng khác: mong đợi {len(e)}, nhận {len(g)}"
        return True, "ok"
    if mode.startswith("float:"):
        return _cmp_tokens(expected.split(), got.split(), _float_eq(float(mode[6:])))
    return _cmp_tokens(expected.split(), got.split(), bytes.__eq__)


def run_custom(checker: Path, inp: Path, expected: Path, got: bytes) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as d:      # Windows không cho mở lại NamedTemporaryFile đang mở
        f = Path(d) / "got.out"
        f.write_bytes(got)
        try:
            p = subprocess.run([*python_argv(), str(checker), str(inp), str(expected), str(f)], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=30, env=python_env(), **NO_WINDOW)
        except subprocess.TimeoutExpired:
            return False, "checker chạy quá 30 giây"
    msg = (p.stdout.strip() or p.stderr.strip()[-300:] or ("ok" if p.returncode == 0 else "sai"))
    return p.returncode == 0, msg


def check(p: Problem, case: TestCase, got: bytes) -> tuple[bool, str]:
    if p.checker == "custom":
        return run_custom(p.dir / "gen" / "checker.py", case.input, case.output, got)
    return compare(case.output.read_bytes(), got, p.checker)
