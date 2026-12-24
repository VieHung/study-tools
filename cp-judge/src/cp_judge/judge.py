"""Chấm lời giải trên toàn bộ test của một bài (kiểu VNOJ: chạy hết mọi test)."""
from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from . import checker, problem, runner
from .problem import Problem

RUNNER_TO_VERDICT = {"tle": "TLE", "mle": "MLE", "re": "RE"}
OUTPUT_KEEP = 64 << 10


@dataclass
class TestVerdict:
    __test__ = False  # không phải test của pytest
    name: str
    verdict: str  # AC | WA | TLE | MLE | RE
    time_ms: int
    message: str
    sample: bool


@dataclass
class JudgeReport:
    verdict: str  # AC | WA | TLE | MLE | RE | CE | NOTESTS | CANCELLED
    compile_log: str = ""
    tests: list[TestVerdict] = field(default_factory=list)
    total_ms: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def _exit_text(code: int) -> str:
    """Windows báo crash bằng mã NTSTATUS (0xC0000005…) thay cho signal."""
    names = {0xC0000005: "truy cập bộ nhớ sai", 0xC0000094: "chia cho 0", 0xC00000FD: "tràn stack"}
    u = code & 0xFFFFFFFF
    return str(code) if u < 0xC0000000 else f"0x{u:08X}" + (f" ({names[u]})" if u in names else "")


def judge_one(p: Problem, argv: list[str], case, static_mb: float = 0.0) -> tuple[TestVerdict, bytes]:
    r = runner.run(argv, case.input.read_bytes(), p.time_limit_ms, p.memory_mb, cwd=p.dir)
    if r.status == "re" and static_mb > p.memory_mb:
        msg = (f"mảng toàn cục/tĩnh ≈ {static_mb:.0f}MB vượt giới hạn {p.memory_mb}MB "
               f"(chương trình chết ngay khi nạp)")
        return TestVerdict(case.name, "MLE", r.time_ms, msg, case.sample), r.stdout
    if r.status == "ok" and r.truncated:
        v, msg = "WA", "output quá dài (vượt 64MB)"
    elif r.status == "ok":
        ok, msg = checker.check(p, case, r.stdout)
        v = "AC" if ok else "WA"
    else:
        v = RUNNER_TO_VERDICT[r.status]
        detail = f"exit {_exit_text(r.exit_code)}" if r.exit_code is not None else f"signal {r.signal}"
        msg = detail if v != "TLE" else f"> {p.time_limit_ms}ms"
        if r.stderr.strip():
            msg += "\n" + r.stderr.strip()[:500]
    return TestVerdict(case.name, v, r.time_ms, msg, case.sample), r.stdout


def judge(p: Problem, solution: Path | None = None, cancel: threading.Event | None = None,
          on_test: Callable[[TestVerdict], None] | None = None,
          update_status: bool = True, outputs: dict[str, bytes] | None = None) -> JudgeReport:
    """`outputs` (nếu truyền) được điền tên test → 64KB đầu stdout, để giao diện so sánh."""
    cases = p.tests()
    if not cases:
        return JudgeReport("NOTESTS")
    if cancel and cancel.is_set():
        return JudgeReport("CANCELLED")
    src = Path(solution) if solution else p.solution_path()
    if not src.is_file():
        return JudgeReport("CE", f"Không tìm thấy file lời giải: {src}")
    comp = runner.compile_source(src)
    if not comp.ok:
        rep = JudgeReport("CE", comp.log)
        _set_status(p, rep, update_status)
        return rep
    rep = JudgeReport("AC", comp.log)
    static_mb = runner.static_memory_mb(comp.argv[0]) if len(comp.argv) == 1 else 0.0
    for case in cases:
        if cancel and cancel.is_set():
            return JudgeReport("CANCELLED", comp.log, rep.tests, rep.total_ms)
        tv, out = judge_one(p, comp.argv, case, static_mb)
        if outputs is not None:
            outputs[case.name] = out[:OUTPUT_KEEP]
        rep.tests.append(tv)
        rep.total_ms += tv.time_ms
        if rep.verdict == "AC" and tv.verdict != "AC":
            rep.verdict = tv.verdict
        if on_test:
            on_test(tv)
    _set_status(p, rep, update_status)
    return rep


def _set_status(p: Problem, rep: JudgeReport, update: bool) -> None:
    if not update:
        return
    new = "ac" if rep.verdict == "AC" else "tried"
    try:
        current = problem.load(p.dir).status  # đọc lại: bản trong bộ nhớ có thể đã cũ
    except (OSError, ValueError):
        current = p.status
    if current == "ac" and new == "tried":
        new = "ac"  # đã từng AC thì giữ (giống VNOJ: bài đã giải vẫn tính là giải)
    p.status = new
    if new != current:
        problem.update(p.dir, status=new)
