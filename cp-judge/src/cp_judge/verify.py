"""Kiểm chứng sol bằng brute, sinh test từ sol (có cổng kiểm chứng), stress test lời giải.

Nguyên tắc: file .out (trừ test mẫu từ đề) chỉ được sinh bằng cách chạy gen/sol.cpp, và chỉ khi
sol đã khớp brute trên ≥ GATE_MIN_ROUNDS test ngẫu nhiên (hoặc người dùng đã AC trên judge gốc).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import shutil
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import tomli_w

from . import checker, problem, runner
from .proc import NO_WINDOW, python_argv, python_env
from .problem import Problem

GATE_MIN_ROUNDS = 200
VERIFY_SEED0 = 1_000_000
STRESS_SEED0 = 2_000_000
BRUTE_TL_MS = 10_000
BRUTE_MB = 2048
last_warnings: list[str] = []


class GateError(Exception):
    """sol chưa đủ mức kiểm chứng để sinh đáp án."""


class GenError(Exception):
    """Lỗi khi chạy gen / sol / brute (thiếu file, biên dịch lỗi, chạy lỗi)."""


@dataclass
class Mismatch:
    seed: int
    args: list[str]
    input: bytes
    expected: bytes
    got: bytes
    message: str

    def to_dict(self, limit: int = 4000) -> dict:
        d = lambda b: b[:limit].decode("utf-8", "replace")  # noqa: E731
        return {"seed": self.seed, "args": self.args, "input": d(self.input),
                "expected": d(self.expected), "got": d(self.got), "message": self.message}


@dataclass
class VerifyResult:
    ok: bool
    samples_ok: bool
    rounds: int
    mismatch: Mismatch | None
    message: str = ""


# ---------------------------------------------------------------- tiện ích
def _gen_dir(p: Problem) -> Path:
    return p.dir / "gen"


def _sol_path(p: Problem) -> Path:
    return _gen_dir(p) / "sol.cpp"


def sol_sha(p: Problem) -> str:
    f = _sol_path(p)
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else ""


def find_brute(p: Problem) -> Path | None:
    for name in ("brute.cpp", "brute.py"):
        f = _gen_dir(p) / name
        if f.is_file():
            return f
    return None


def _compile(src: Path, what: str) -> list[str]:
    c = runner.compile_source(src)
    if not c.ok:
        raise GenError(f"Biên dịch {what} lỗi:\n{c.log}")
    return c.argv


def _records(p: Problem) -> dict:
    f = _gen_dir(p) / "tests.toml"
    return tomllib.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def _save_records(p: Problem, rec: dict) -> None:
    (_gen_dir(p) / "tests.toml").write_text(tomli_w.dumps(rec), encoding="utf-8")


def _set_verified(p: Problem, level: str, rounds: int = 0) -> None:
    p.verified = {"level": level, "rounds": rounds,
                  "date": _dt.datetime.now().isoformat(timespec="seconds"), "sol_sha": sol_sha(p)}
    problem.update(p.dir, verified=p.verified)  # chỉ ghi trường verified, không đè status/solution


def check_bytes(p: Problem, inp: bytes, expected: bytes, got: bytes) -> tuple[bool, str]:
    if p.checker != "custom":
        return checker.compare(expected, got, p.checker)
    with tempfile.TemporaryDirectory() as d:
        fi, fe = Path(d) / "t.in", Path(d) / "t.out"
        fi.write_bytes(inp)
        fe.write_bytes(expected)
        return checker.run_custom(_gen_dir(p) / "checker.py", fi, fe, got)


def gen_input(p: Problem, seed: int, args: list[str]) -> bytes:
    g = _gen_dir(p) / "gen.py"
    if not g.is_file():
        raise GenError(f"Thiếu {g}")
    try:
        r = subprocess.run([*python_argv(), str(g), str(seed), *args], capture_output=True,
                           timeout=60, cwd=_gen_dir(p), env=python_env(), **NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise GenError(f"gen.py chạy quá 60 giây (seed {seed})") from e
    if r.returncode != 0:
        raise GenError(f"gen.py lỗi (seed {seed}):\n{r.stderr.decode('utf-8', 'replace')[-2000:]}")
    return r.stdout.replace(b"\r\n", b"\n")


def _run_ref(argv: list[str], inp: bytes, what: str) -> bytes:
    r = runner.run(argv, inp, BRUTE_TL_MS, BRUTE_MB)
    if r.status != "ok" or r.truncated:
        raise GenError(f"{what} chạy lỗi ({r.status}, exit {r.exit_code}, signal {r.signal}):\n"
                       f"{r.stderr[-1500:]}")
    return r.stdout


def default_args(p: Problem) -> list[str]:
    return list(_records(p).get("verify", {}).get("args", []))


# ---------------------------------------------------------------- verify
def verify(p: Problem, rounds: int = GATE_MIN_ROUNDS, args: list[str] | None = None,
           on_progress: Callable[[int], None] | None = None) -> VerifyResult:
    args = default_args(p) if args is None else list(args)
    if not _sol_path(p).is_file():
        raise GenError(f"Thiếu {_sol_path(p)}")
    sol = _compile(_sol_path(p), "sol.cpp")

    for case in (c for c in p.tests() if c.sample):
        r = runner.run(sol, case.input.read_bytes(), BRUTE_TL_MS, BRUTE_MB)
        ok, msg = (checker.check(p, case, r.stdout) if r.status == "ok"
                   else (False, f"sol {r.status}"))
        if not ok:
            _set_verified(p, "none")
            mm = Mismatch(-1, [], case.input.read_bytes(), case.output.read_bytes(), r.stdout,
                          f"sai test mẫu {case.name}: {msg}")
            return VerifyResult(False, False, 0, mm, mm.message)

    brute_src = find_brute(p)
    if brute_src is None:
        _set_verified(p, "sol=samples")
        return VerifyResult(False, True, 0, None, "Không có gen/brute.cpp|py — chỉ đạt sol=samples")
    brute = _compile(brute_src, brute_src.name)

    for i in range(rounds):
        seed = VERIFY_SEED0 + i
        inp = gen_input(p, seed, args)
        exp = _run_ref(brute, inp, brute_src.name)
        r = runner.run(sol, inp, BRUTE_TL_MS, BRUTE_MB)
        if r.status != "ok":
            ok, msg = False, f"sol {r.status} (exit {r.exit_code}, signal {r.signal})"
        else:
            ok, msg = check_bytes(p, inp, exp, r.stdout)
        if not ok:
            _set_verified(p, "sol=samples")
            mm = Mismatch(seed, args, inp, exp, r.stdout, msg)
            return VerifyResult(False, True, i, mm, f"sol lệch brute ở vòng {i + 1}: {msg}")
        if on_progress:
            on_progress(i + 1)

    _set_verified(p, "sol=brute", rounds)
    return VerifyResult(True, True, rounds, None, f"sol khớp brute trên {rounds} test")


def make_samples(p: Problem) -> list[str]:
    """Tạo tests/sample-*.out còn thiếu bằng cách chạy brute (ưu tiên, vì hiển nhiên đúng) hoặc sol.
    Dùng cho bài tự soạn; .out đã có (vd chép từ đề gốc) được giữ nguyên."""
    src = find_brute(p) or (_sol_path(p) if _sol_path(p).is_file() else None)
    if src is None:
        raise GenError("Cần gen/brute.cpp|py hoặc gen/sol.cpp để tạo output mẫu.")
    argv = None
    made = []
    for f in sorted((p.dir / "tests").glob("sample*.in")):
        out = f.with_suffix(".out")
        if out.exists():
            continue
        argv = argv or _compile(src, src.name)
        out.write_bytes(_run_ref(argv, f.read_bytes(), src.name))
        made.append(out.name)
    return made


def mark_user_ac(p: Problem, src: Path) -> None:
    _gen_dir(p).mkdir(exist_ok=True)
    if Path(src).resolve() != _sol_path(p).resolve():
        shutil.copy(src, _sol_path(p))
    _set_verified(p, "user-ac")


def gate_ok(p: Problem) -> tuple[bool, str]:
    v = p.verified
    lvl = v.get("level")
    if lvl not in ("sol=brute", "user-ac"):
        return False, f"sol chưa kiểm chứng (mức hiện tại: {lvl}). Chạy `cpj verify` trước."
    if lvl == "sol=brute" and int(v.get("rounds", 0)) < GATE_MIN_ROUNDS:
        return False, (f"sol chưa kiểm chứng đủ: mới {v.get('rounds')} vòng, "
                       f"cần ≥ {GATE_MIN_ROUNDS}.")
    if v.get("sol_sha") != sol_sha(p):
        return False, "sol chưa kiểm chứng lại: gen/sol.cpp đã thay đổi sau lần verify gần nhất."
    return True, ""


# ---------------------------------------------------------------- gentest
def _next_number(p: Problem) -> int:
    nums = [int(c.name) for c in p.tests() if c.name.isdigit()]
    return max(nums, default=0) + 1


def gentest(p: Problem, spec: Path) -> list[str]:
    global last_warnings
    ok, why = gate_ok(p)
    if not ok:
        raise GateError(why)
    groups = tomllib.loads(Path(spec).read_text(encoding="utf-8")).get("group", [])
    if not groups:
        raise GenError("Spec không có [[group]] nào.")
    sol = _compile(_sol_path(p), "sol.cpp")
    rec = _records(p)
    gen_list = rec.setdefault("generated", [])
    tdir = p.dir / "tests"
    tdir.mkdir(exist_ok=True)
    n = _next_number(p)
    width = 2
    names, warnings = [], []
    for g in groups:
        gargs = [str(a) for a in g.get("args", [])]
        for k in range(int(g.get("count", 1))):
            seed = int(g.get("seed", 1)) + k
            inp = gen_input(p, seed, gargs)
            r = runner.run(sol, inp, max(10 * p.time_limit_ms, BRUTE_TL_MS), max(p.memory_mb, 256))
            if r.status != "ok" or r.truncated:
                raise GenError(f"sol chạy lỗi khi sinh test (nhóm {g.get('name')}, seed {seed}): "
                               f"{r.status}\n{r.stderr[-1500:]}")
            if r.time_ms > p.time_limit_ms / 2:
                warnings.append(f"test {n:0{width}d}: sol chạy {r.time_ms}ms "
                                f"(> 50% time limit {p.time_limit_ms}ms)")
            name = f"{n:0{width}d}"
            (tdir / f"{name}.in").write_bytes(inp)
            (tdir / f"{name}.out").write_bytes(r.stdout)
            gen_list.append({"name": name, "group": str(g.get("name", "")), "seed": seed,
                             "args": gargs})
            names.append(name)
            n += 1
    _save_records(p, rec)
    last_warnings = warnings
    return names


# ---------------------------------------------------------------- stress
def stress(p: Problem, rounds: int = 1000, args: list[str] | None = None,
           on_progress: Callable[[int], None] | None = None) -> Mismatch | None:
    args = default_args(p) if args is None else list(args)
    ref_src = find_brute(p) or (_sol_path(p) if _sol_path(p).is_file() else None)
    if ref_src is None:
        raise GenError("Cần gen/brute.cpp|py hoặc gen/sol.cpp để stress test.")
    ref = _compile(ref_src, ref_src.name)
    user = _compile(p.solution_path(), "lời giải của bạn")
    found: list[Mismatch] = []
    for i in range(rounds):
        seed = STRESS_SEED0 + i
        inp = gen_input(p, seed, args)
        exp = _run_ref(ref, inp, ref_src.name)
        r = runner.run(user, inp, p.time_limit_ms, p.memory_mb)
        if r.status != "ok":
            ok, msg = False, r.status.upper()
        else:
            ok, msg = check_bytes(p, inp, exp, r.stdout)
        if not ok:
            found.append(Mismatch(seed, args, inp, exp, r.stdout, msg))
            if len(found) >= 5:
                break
        if on_progress:
            on_progress(i + 1)
    return min(found, key=lambda m: len(m.input)) if found else None

