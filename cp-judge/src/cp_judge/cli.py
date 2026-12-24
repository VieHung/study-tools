"""CLI `cpj`: engine dùng chung cho người dùng, app và Claude Code.

Mã thoát: 0 = thành công/AC · 1 = WA/TLE/MLE/RE/CE, verify hoặc stress lệch, lỗi khi chạy gen/sol
· 2 = dùng sai lệnh, bài không tồn tại, cổng kiểm chứng từ chối, không clone được.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import fetch, judge, library, problem, proc, verify
from .problem import Problem

STOP_OPTS = {"--json", "--rounds", "--spec", "--solution", "--tag", "--status"}


class UsageError(Exception):
    pass


def _split_args(argv: list[str]) -> tuple[list[str], list[str] | None]:
    """Tách `--args a b c` (các giá trị có thể bắt đầu bằng --) ra khỏi argv."""
    if "--args" not in argv:
        return argv, None
    i = argv.index("--args")
    j = i + 1
    while j < len(argv) and argv[j] not in STOP_OPTS:
        j += 1
    return argv[:i] + argv[j:], argv[i + 1:j]


def _emit(args, data, text: str) -> None:
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print(text)


def _get(slug: str) -> Problem:
    try:
        return problem.get(slug)
    except KeyError:
        raise UsageError(f"Không có bài '{slug}' trong {problem.library_root()}") from None


def _files(p: Problem) -> list[str]:
    return sorted(f.relative_to(p.dir).as_posix() for f in p.dir.rglob("*")
                  if f.is_file() and f.parts[len(p.dir.parts)] != "tests")


# ------------------------------------------------------------------ lệnh
def cmd_clone(a) -> int:
    html = Path(a.html).read_text(encoding="utf-8") if a.html else None
    p = library.clone(a.url, html=html)
    _emit(a, {"slug": p.slug, "dir": str(p.dir), "samples": len(p.tests())},
          f"Đã tạo bài {p.slug} ({p.title}) tại {p.dir} — {len(p.tests())} test mẫu")
    return 0


def cmd_new(a) -> int:
    root = problem.library_root()
    if (root / a.slug / "problem.toml").exists():
        raise UsageError(f"Bài '{a.slug}' đã tồn tại.")
    if a.pasted:
        p = problem.create(root, a.slug, a.title or a.slug, "pasted")
        (p.dir / "statement.md").write_text(f"# {p.title}\n\n(dán đề vào đây)\n", encoding="utf-8")
    else:
        if not a.src:
            raise UsageError("Cần --from <thư mục> hoặc --pasted.")
        try:
            p = library.new_from_dir(Path(a.src), a.slug)
        except ValueError as e:
            raise UsageError(str(e)) from None
    _emit(a, {"slug": p.slug, "dir": str(p.dir)}, f"Đã tạo bài {p.slug} tại {p.dir}")
    return 0


def cmd_show(a) -> int:
    p = _get(a.slug)
    d = {"slug": p.slug, "dir": str(p.dir), **p.to_dict(), "solution": str(p.solution_path()),
         "tests": [c.name for c in p.tests()], "files": _files(p)}
    _emit(a, d, "\n".join(f"{k}: {v}" for k, v in d.items()))
    return 0


def cmd_verify(a) -> int:
    p = _get(a.slug)
    r = verify.verify(p, rounds=a.rounds, args=a.args)
    d = {"ok": r.ok, "samples_ok": r.samples_ok, "rounds": r.rounds, "message": r.message,
         "level": p.verified["level"], "mismatch": r.mismatch.to_dict() if r.mismatch else None}
    text = r.message
    if r.mismatch:
        m = r.mismatch
        text += (f"\n--- input (seed {m.seed}) ---\n{m.to_dict()['input']}"
                 f"--- brute ---\n{m.to_dict()['expected']}--- sol ---\n{m.to_dict()['got']}")
    _emit(a, d, text)
    return 0 if r.ok else 1


def cmd_gentest(a) -> int:
    p = _get(a.slug)
    names = verify.gentest(p, Path(a.spec))
    d = {"created": names, "warnings": verify.last_warnings}
    _emit(a, d, f"Đã sinh {len(names)} test: {', '.join(names)}"
          + "".join(f"\n⚠ {w}" for w in verify.last_warnings))
    return 0


def cmd_judge(a) -> int:
    p = _get(a.slug)
    r = judge.judge(p, solution=Path(a.solution) if a.solution else None,
                    update_status=a.solution is None)
    lines = [f"{t.name:<12} {t.verdict:<4} {t.time_ms:>6}ms  {t.message if t.verdict != 'AC' else ''}"
             .rstrip() for t in r.tests]
    if r.verdict == "CE":
        lines.append(r.compile_log)
    lines.append(f"==> {r.verdict}  ({sum(t.verdict == 'AC' for t in r.tests)}/{len(r.tests)} test,"
                 f" {r.total_ms}ms)")
    _emit(a, r.to_dict(), "\n".join(lines))
    return 0 if r.verdict == "AC" else 1


def cmd_stress(a) -> int:
    p = _get(a.slug)
    m = verify.stress(p, rounds=a.rounds, args=a.args)
    d = {"mismatch": m.to_dict() if m else None}
    if m:
        md = m.to_dict()
        text = (f"Lệch ở seed {m.seed}: {m.message}\n--- input ---\n{md['input']}"
                f"--- mong đợi ---\n{md['expected']}--- của bạn ---\n{md['got']}")
    else:
        text = f"Không tìm thấy test lệch sau {a.rounds} vòng."
    _emit(a, d, text)
    return 1 if m else 0


def cmd_list(a) -> int:
    ps = [p for p in problem.list_problems()
          if (not a.tag or a.tag in p.tags) and (not a.status or p.status == a.status)]
    d = [{"slug": p.slug, "title": p.title, "status": p.status, "tags": p.tags,
          "level": p.verified.get("level")} for p in ps]
    for err in problem.last_errors:
        print(f"⚠ Bỏ qua {err}", file=sys.stderr)
    _emit(a, d, "\n".join(f"{p.status:<6} {p.slug:<32} {p.title}" for p in ps) or "(trống)")
    return 0


def cmd_import(a) -> int:
    f = Path(a.file).expanduser().resolve()
    if not f.is_file():
        raise UsageError(f"Không có file {f}")
    if a.url:
        p = library.clone(a.url)
    elif a.slug:
        p = _get(a.slug)
    else:
        raise UsageError("Cần --url hoặc --slug.")
    p = problem.update(p.dir, solution=str(f))
    _emit(a, {"slug": p.slug, "solution": p.solution}, f"Bài {p.slug} giờ dùng lời giải {f}")
    return 0


def cmd_mark_ac(a) -> int:
    p = _get(a.slug)
    f = Path(a.file).expanduser()
    if not f.is_file():
        raise UsageError(f"Không có file {f}")
    if not a.yes:
        if not sys.stdin.isatty():
            raise UsageError("mark-ac cần người dùng xác nhận: chạy trong terminal, hoặc thêm --yes "
                             "nếu bạn chắc chắn lời giải này đã AC trên judge gốc.")
        ans = input(f"Xác nhận {f.name} đã AC trên judge gốc ({p.source})? [y/N] ").strip().lower()
        if ans not in ("y", "yes", "c", "co", "có"):
            raise UsageError("Đã hủy.")
    verify.mark_user_ac(p, f)
    _emit(a, {"slug": p.slug, "level": "user-ac"},
          f"Đã ghi nhận {f.name} làm lời giải chuẩn (AC trên judge gốc) cho {p.slug}")
    return 0


def cmd_samples(a) -> int:
    p = _get(a.slug)
    made = verify.make_samples(p)
    _emit(a, {"created": made}, f"Đã tạo {len(made)} file: {', '.join(made)}" if made
          else "Không có sample-*.in nào thiếu .out")
    return 0


# ------------------------------------------------------------------ parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="cpj", description="CP Judge — chấm bài trên máy kiểu VNOJ")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
        sp.set_defaults(fn=fn)
        return sp

    sp = add("clone", cmd_clone, "clone đề từ VNOJ / Codeforces / AtCoder")
    sp.add_argument("url")
    sp.add_argument("--html", help="dùng file HTML đã lưu bằng trình duyệt thay vì tải")
    sp = add("new", cmd_new, "tạo bài từ thư mục soạn sẵn hoặc bài dán tay")
    sp.add_argument("slug")
    sp.add_argument("--from", dest="src")
    sp.add_argument("--pasted", action="store_true")
    sp.add_argument("--title")
    sp = add("show", cmd_show, "xem thông tin một bài")
    sp.add_argument("slug")
    sp = add("verify", cmd_verify, "kiểm chứng gen/sol.cpp bằng brute")
    sp.add_argument("slug")
    sp.add_argument("--rounds", type=int, default=verify.GATE_MIN_ROUNDS)
    sp = add("gentest", cmd_gentest, "sinh test (đáp án từ sol đã kiểm chứng)")
    sp.add_argument("slug")
    sp.add_argument("--spec", required=True)
    sp = add("judge", cmd_judge, "chấm lời giải")
    sp.add_argument("slug")
    sp.add_argument("--solution")
    sp = add("stress", cmd_stress, "so lời giải của bạn với brute trên test ngẫu nhiên")
    sp.add_argument("slug")
    sp.add_argument("--rounds", type=int, default=1000)
    sp = add("list", cmd_list, "liệt kê bài")
    sp.add_argument("--tag")
    sp.add_argument("--status", choices=["todo", "tried", "ac"])
    sp = add("import", cmd_import, "gắn file .cpp có sẵn vào một bài")
    sp.add_argument("file")
    sp.add_argument("--url")
    sp.add_argument("--slug")
    sp = add("mark-ac", cmd_mark_ac, "ghi nhận lời giải đã AC trên judge gốc làm sol")
    sp.add_argument("slug")
    sp.add_argument("file")
    sp.add_argument("--yes", action="store_true", help="bỏ qua câu hỏi xác nhận")
    sp = add("samples", cmd_samples, "tạo sample-*.out còn thiếu bằng cách chạy brute (hoặc sol)")
    sp.add_argument("slug")
    return ap


def run_python(args: list[str]) -> int:
    """Nội bộ: bản đóng gói tự chạy gen.py / checker.py / lời giải .py khi máy không có Python.
    Chỉ app và `cpj` gọi được (CPJ_RUN_PYTHON) — Claude không có đường chạy Python tuỳ ý qua `cpj`."""
    if os.environ.get("CPJ_RUN_PYTHON") != "1" or not args:
        print("Lỗi: lệnh nội bộ.", file=sys.stderr)
        return 2
    import runpy
    sys.argv = args
    sys.path.insert(0, str(Path(args[0]).resolve().parent))
    runpy.run_path(args[0], run_name="__main__")
    return 0


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        proc.restore_env()
        proc.utf8_stdio()
        if sys.argv[1:2] == ["run-python"]:
            return run_python(sys.argv[2:])
    argv = list(sys.argv[1:] if argv is None else argv)
    argv, extra = _split_args(argv)
    try:
        a = build_parser().parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0) and 2
    a.args = extra
    try:
        return a.fn(a)
    except (UsageError, verify.GateError, fetch.FetchError) as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    except verify.GenError as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
