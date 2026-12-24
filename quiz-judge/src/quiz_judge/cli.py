"""Lệnh `qj` — engine của Quiz Judge (dùng trực tiếp hoặc qua skill Claude Code).

Mã thoát: 0 = thành công/đúng · 1 = đề lỗi / trả lời sai · 2 = dùng sai lệnh.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import library, proc
from .calc import CalcError, calc, fmt
from .grading import STATUS_NAMES, grade, key_text
from .model import TYPE_NAMES, Quiz

KEY_NAMES = {"user": "bạn đã xác nhận", "doc": "từ tài liệu", "claude": "Claude giải (chưa xác nhận)"}


class UsageError(Exception):
    pass


def _out(args, data, text: str) -> None:
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        print(text)


def _entry(slug: str) -> library.Entry:
    try:
        return library.get(slug)
    except KeyError:
        raise UsageError(f"không có đề “{slug}” trong {library.library_root()}") from None


def _quiz_from(target: str) -> tuple[Quiz | None, list[str], library.Entry | None]:
    p = Path(target).expanduser()
    if p.exists() and (p.is_file() or (p / library.QUIZ_FILE).is_file()):
        try:
            raw, warns, _ = library.read_source(p)
        except (ValueError, OSError) as ex:
            return None, [str(ex)], None
        except Exception as ex:  # tomllib / json
            return None, [f"lỗi đọc file: {ex}"], None
        errs = library.validate_raw(raw)
        return (None if errs else Quiz.model_validate(raw)), errs, None
    e = _entry(target)
    return e.quiz, e.errors, e


def _info(e: library.Entry) -> dict:
    qz = e.quiz
    d = {"slug": e.slug, "dir": str(e.dir), "file": str(e.path), "title": e.title, "subject": e.subject,
         "valid": qz is not None, "errors": e.errors}
    if qz:
        types: dict[str, int] = {}
        for q in qz.questions:
            types[q.type] = types.get(q.type, 0) + 1
        st = library.stats(e)
        d.update(source=qz.source, tags=qz.tags, questions=len(qz.questions), points=qz.total_points,
                 time_limit_min=qz.time_limit_min, types=types, keys=e.key_summary(), flags=e.flags(),
                 attempts=st["attempts"], best=st["best"], last=st["last"], due=len(e.due()),
                 qnotes=len(e.qnotes()))
    return d


# ---- lệnh ---------------------------------------------------------------------------------------
FORMAT_FILE = Path(__file__).parent / "assets" / "format.md"


def cmd_format(args) -> int:
    text = FORMAT_FILE.read_text(encoding="utf-8")
    _out(args, {"format": text}, text)
    return 0


def cmd_path(args) -> int:
    print(library.library_root())
    return 0


def cmd_list(args) -> int:
    rows = []
    for e in library.list_all():
        if args.subject and args.subject.casefold() not in e.subject.casefold():
            continue
        rows.append(_info(e))
    lines = []
    for r in rows:
        if not r["valid"]:
            lines.append(f"✗ {r['slug']:32} {r['title']} — LỖI: {r['errors'][0] if r['errors'] else ''}")
            continue
        best = f" · tốt nhất {r['best']:g}%" if r["best"] is not None else ""
        lines.append(f"  {r['slug']:32} [{r['subject'] or '-'}] {r['title']} — {r['questions']} câu{best}")
    _out(args, rows, "\n".join(lines) or f"(thư viện trống: {library.library_root()})")
    return 0


def cmd_show(args) -> int:
    e = _entry(args.slug)
    d = _info(e)
    lines = [f"{e.title}  ({e.slug})", f"File: {e.path}"]
    if e.errors:
        lines += ["LỖI:"] + [f"  - {x}" for x in e.errors]
    if e.quiz:
        k = d["keys"]
        lines.append(f"Môn: {e.subject or '-'} · {d['questions']} câu · {d['points']:g} điểm · "
                     f"đáp án: {k['doc']} từ tài liệu, {k['claude']} Claude giải, {k['user']} đã xác nhận")
        lines.append(f"Đã làm {d['attempts']} lần" + (f", tốt nhất {d['best']:g}%" if d["best"] is not None else "")
                     + (f" · ⏰ {d['due']} câu đến hạn ôn" if d["due"] else "")
                     + (f" · {d['qnotes']} ghi chú theo câu (qj notes)" if d["qnotes"] else ""))
        if args.keys:
            st = e.state()
            d["items"] = []
            for i, q in enumerate(e.quiz.questions, 1):
                src = e.key_source(q, st)
                d["items"].append({"id": q.id, "type": q.type, "key": key_text(q), "key_source": src,
                                   "flag": d["flags"].get(q.id)})
                flag = f"  ⚑ {d['flags'][q.id]}" if q.id in d["flags"] else ""
                lines.append(f"{i:>3}. [{q.id}] {TYPE_NAMES[q.type]} — {key_text(q)}  ({KEY_NAMES[src]}){flag}")
    _out(args, d, "\n".join(lines))
    return 0 if e.quiz else 1


def cmd_validate(args) -> int:
    qz, errs, _ = _quiz_from(args.target)
    d = {"valid": qz is not None, "errors": errs}
    if qz:
        d.update(questions=len(qz.questions), points=qz.total_points)
        text = f"✓ Hợp lệ: {len(qz.questions)} câu, {qz.total_points:g} điểm."
    else:
        text = "✗ Chưa hợp lệ:\n" + "\n".join(f"  - {x}" for x in errs)
    _out(args, d, text)
    return 0 if qz else 1


def cmd_new(args) -> int:
    src = Path(args.src).expanduser()
    if not src.exists():
        raise UsageError(f"không thấy {src}")
    try:
        raw, warns, img_dir = library.read_source(src)
    except Exception as ex:  # noqa: BLE001
        raise UsageError(f"không đọc được {src}: {ex}") from None
    if args.title:
        raw["title"] = args.title
    if args.subject:
        raw["subject"] = args.subject
    if args.source:
        raw["source"] = args.source
    slug = args.slug or library.slugify(str(raw.get("title") or src.stem))
    try:
        e = library.create(slug, raw, images_from=img_dir, overwrite=args.force)
    except ValueError as ex:
        _out(args, {"ok": False, "error": str(ex), "warnings": warns}, f"✗ {ex}")
        return 1
    if e.quiz and args.force:
        library.regrade(e)
    d = {"ok": True, **_info(e), "warnings": warns}
    text = f"✓ Đã tạo đề {slug}: {d['questions']} câu → {e.path}"
    if warns:
        text += "\nCảnh báo:\n" + "\n".join(f"  - {w}" for w in warns)
    _out(args, d, text)
    return 0


def parse_answer(q, s: str):
    """Câu trả lời dạng chữ trên dòng lệnh → response cho grading."""
    s = s.strip()
    if s.startswith(("{", "[")):
        try:
            return json.loads(s)
        except ValueError:
            pass
    if q.type == "single":
        return _letter(s, len(q.options))
    if q.type == "multiple":
        return [_letter(x, len(q.options)) for x in s.replace(";", ",").split(",") if x.strip()]
    if q.type == "matching":
        resp = {}
        for part in s.split(";"):
            if "=" not in part:
                continue
            left, right = (x.strip() for x in part.split("=", 1))
            for i, p in enumerate(q.pairs):
                if left == p.left.strip() or left == str(i + 1):
                    resp[str(i)] = right
        return resp
    return s


def _letter(x: str, n: int) -> int:
    x = x.strip()
    if len(x) == 1 and x.isalpha():
        i = ord(x.upper()) - 65
    else:
        try:
            i = int(x) - 1
        except ValueError:
            raise UsageError(f"phương án “{x}” không hợp lệ (dùng A, B, … hoặc 1, 2, …)") from None
    if not 0 <= i < n:
        raise UsageError(f"phương án “{x}” không tồn tại (câu có {n} phương án)")
    return i


def cmd_check(args) -> int:
    qz, errs, _ = _quiz_from(args.target)
    if qz is None:
        raise UsageError("đề chưa hợp lệ: " + "; ".join(errs))
    try:
        q = qz.question(args.qid)
    except KeyError:
        raise UsageError(f"không có câu {args.qid}") from None
    resp = parse_answer(q, args.answer)
    g = grade(q, resp)
    d = {"qid": q.id, "response": resp, **g.to_dict(), "key": key_text(q)}
    text = f"{STATUS_NAMES[g.status]}: {g.score:g}/{g.max:g} điểm" + (f" — {g.message}" if g.message else "")
    text += f"\nĐáp án: {key_text(q)}"
    _out(args, d, text)
    return 0 if g.status == "correct" else 1


def cmd_calc(args) -> int:
    expr = " ".join(args.expr)
    try:
        v = calc(expr)
    except CalcError as ex:
        _out(args, {"ok": False, "error": str(ex)}, f"✗ {ex}")
        return 1
    text = fmt(v)
    small = isinstance(v, (float, bool)) or (isinstance(v, int) and v.bit_length() < 13_000)
    _out(args, {"ok": True, "expr": expr, "value": v if small else text}, text)
    return 0


def cmd_stats(args) -> int:
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    st = library.stats(e)
    lines = [f"{e.title}: {st['attempts']} lượt"]
    if st["attempts"]:
        lines.append(f"Tốt nhất {st['best']:g}% · gần nhất {st['last']:g}% · trung bình {st['avg']:g}%")
        hard = sorted(st["per_question"].items(), key=lambda kv: kv[1]["correct"] / kv[1]["seen"])[:10]
        lines.append("Câu hay sai: " + ", ".join(f"{k} ({v['correct']}/{v['seen']})" for k, v in hard))
    _out(args, st, "\n".join(lines))
    return 0


def cmd_notes(args) -> int:
    from . import session
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    d = {"slug": e.slug, "notes_file": str(e.notes_file), "notes": e.notes(), "questions": session.note_list(e),
         "due": e.due(), "pinned": e.pinned()}
    text = session.export_markdown(e)
    if d["due"]:
        text += f"\n\n---\nĐến hạn ôn hôm nay: {', '.join(d['due'])}"
    if d["pinned"]:
        text += f"\n\nCâu đã ghim 📌: {', '.join(d['pinned'])}"
    _out(args, d, text)
    return 0


def cmd_pin(args) -> int:
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    valid = {q.id for q in e.quiz.questions}
    bad = [q for q in args.qids if q not in valid]
    if bad:
        raise UsageError(f"không có câu {', '.join(bad)}")
    for qid in args.qids:
        e.pin(qid, on=not args.undo)
    _out(args, {"ok": True, "qids": args.qids, "pinned": e.pinned()},
         f"📌 {'Bỏ ghim' if args.undo else 'Đã ghim'} {len(args.qids)} câu — đề có {len(e.pinned())} câu đã ghim.")
    return 0


def cmd_pins(args) -> int:
    from . import session
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    items = session.pinned_view(e)["items"]
    rows = [{"id": it["id"], "n": it["n"], "at": it["pinned_at"], "seen": it["seen"], "correct": it["correct"]}
            for it in items]
    text = "\n".join(f"Câu {r['n']} ({r['id']}) · ghim {r['at'][:10]} · đúng {r['correct']}/{r['seen']}" for r in rows)
    _out(args, {"slug": e.slug, "pinned": rows}, text or "Chưa ghim câu nào.")
    return 0


def cmd_regrade(args) -> int:
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    n = library.regrade(e)
    _out(args, {"ok": True, "regraded": n}, f"✓ Đã chấm lại {n} lượt.")
    return 0


def in_claude() -> bool:
    """Đang chạy trong phiên Claude (khung chat của app đặt QJ_CLAUDE; Claude Code đặt CLAUDECODE)."""
    return bool(os.environ.get("QJ_CLAUDE") or os.environ.get("CLAUDECODE"))


def cmd_confirm(args) -> int:
    if in_claude():
        raise UsageError("chỉ người dùng được xác nhận đáp án — dùng nút ✓ trong app, hoặc chạy lệnh này ở terminal "
                         "thường (không phải trong phiên Claude). Claude hãy dùng `qj flag`.")
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    qids = [q.id for q in e.quiz.questions] if args.all else args.qids
    if not qids:
        raise UsageError("cần id câu hỏi (hoặc --all)")
    for qid in qids:
        try:
            e.confirm(qid, on=not args.undo)
        except KeyError:
            raise UsageError(f"không có câu {qid}") from None
    _out(args, {"ok": True, "qids": qids}, f"✓ {'Bỏ xác nhận' if args.undo else 'Đã xác nhận'} {len(qids)} câu.")
    return 0


def cmd_flag(args) -> int:
    e = _entry(args.slug)
    if not e.quiz:
        raise UsageError("đề chưa hợp lệ")
    try:
        e.flag(args.qid, None if args.clear else (args.note or "nghi đáp án sai"))
    except KeyError:
        raise UsageError(f"không có câu {args.qid}") from None
    _out(args, {"ok": True}, "✓ Đã bỏ cờ." if args.clear else f"⚑ Đã gắn cờ câu {args.qid}.")
    return 0


def _pdf_bin(name: str) -> str:
    exe = shutil.which(name)
    if not exe:
        raise UsageError(f"không thấy lệnh {name} — cài poppler (Ubuntu: sudo apt install poppler-utils; "
                         "Windows: winget install oschwartz10612.Poppler)")
    return exe


def _safe_out(path: str) -> Path:
    """File ảnh ra phải là .png nằm trong thư viện và không nằm trong .qj/ (trạng thái + lịch sử)."""
    out = Path(path).expanduser()
    if not out.is_absolute():
        out = Path.cwd() / out
    out = out.resolve()
    root = library.library_root().resolve()
    if out.suffix.lower() != ".png":
        raise UsageError("--out phải là file .png")
    if root not in out.parents:
        raise UsageError(f"--out phải nằm trong thư viện {root}")
    if any(part == ".qj" for part in out.relative_to(root).parts):
        raise UsageError("không được ghi vào thư mục .qj/")
    return out


def cmd_pdf(args) -> int:
    src = Path(args.file).expanduser()
    if not src.is_file():
        raise UsageError(f"không thấy {src}")
    if args.action == "info":
        r = subprocess.run([_pdf_bin("pdfinfo"), str(src)], capture_output=True, text=True, encoding="utf-8", errors="replace", **proc.NO_WINDOW)
        info = dict(ln.split(":", 1) for ln in r.stdout.splitlines() if ":" in ln)
        info = {k.strip(): v.strip() for k, v in info.items()}
        _out(args, info, r.stdout.strip() or r.stderr.strip())
        return 0 if r.returncode == 0 else 1
    if args.action == "text":
        cmd = [_pdf_bin("pdftotext"), "-layout"]
        if args.first:
            cmd += ["-f", str(args.first)]
        if args.last:
            cmd += ["-l", str(args.last)]
        r = subprocess.run(cmd + [str(src), "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", **proc.NO_WINDOW)
        _out(args, {"text": r.stdout}, r.stdout)
        return 0 if r.returncode == 0 else 1
    # render
    if not args.page or not args.out:
        raise UsageError("render cần --page và --out")
    out = _safe_out(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [_pdf_bin("pdftoppm"), "-f", str(args.page), "-l", str(args.page), "-r", str(args.dpi), "-singlefile", "-png"]
    if args.crop:
        try:
            x, y, w, h = (int(v) for v in args.crop.split(","))
        except ValueError:
            raise UsageError("--crop dạng X,Y,W,H (pixel ở độ phân giải --dpi)") from None
        cmd += ["-x", str(x), "-y", str(y), "-W", str(w), "-H", str(h)]
    r = subprocess.run(cmd + [str(src), str(out.with_suffix(""))], capture_output=True, text=True, encoding="utf-8", errors="replace", **proc.NO_WINDOW)
    ok = r.returncode == 0 and out.is_file()
    _out(args, {"ok": ok, "out": str(out), "error": r.stderr.strip()}, f"✓ {out}" if ok else f"✗ {r.stderr.strip()}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qj", description="Quiz Judge — thư viện đề trắc nghiệm + chấm điểm.")
    p.add_argument("--json", action="store_true", help="in kết quả dạng JSON")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, help_):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        sp.set_defaults(fn=fn)
        return sp

    add("path", cmd_path, "in thư mục thư viện")
    sp = add("list", cmd_list, "liệt kê đề")
    sp.add_argument("--subject")
    sp = add("show", cmd_show, "thông tin một đề")
    sp.add_argument("slug")
    sp.add_argument("--keys", action="store_true", help="in đáp án từng câu và nguồn đáp án")
    sp = add("validate", cmd_validate, "kiểm tra đề (slug, thư mục nháp, .toml/.json/.gift)")
    sp.add_argument("target")
    sp = add("format", cmd_format, "in đặc tả định dạng quiz.toml (kèm ví dụ 5 dạng câu)")
    for name, help_ in (("new", "tạo đề từ bản nháp: qj new <slug> --from <thư mục có quiz.toml | .toml | .json | .gift>"),
                        ("import", "nhập đề từ file GIFT (Moodle) / JSON / TOML: qj import <file> [--slug S]")):
        sp = add(name, cmd_new, help_)
        if name == "new":
            sp.add_argument("slug")
            sp.add_argument("--from", dest="src", required=True)
        else:
            sp.add_argument("src")
            sp.add_argument("--slug")
        sp.add_argument("--title")
        sp.add_argument("--subject")
        sp.add_argument("--source")
        sp.add_argument("--force", action="store_true", help="ghi đè quiz.toml nếu đề đã có (giữ lịch sử, chấm lại)")
    sp = add("check", cmd_check, "chấm thử một câu trả lời: qj check <đề> <id câu> <trả lời>")
    sp.add_argument("target")
    sp.add_argument("qid")
    sp.add_argument("answer", help="single: B · multiple: A,C · số/chuỗi: nguyên văn · "
                                   "matching: 'trái1=phải1; 2=phải2' hoặc JSON")
    sp = add("calc", cmd_calc, "tính biểu thức (log2, sqrt, inv(a,m), powmod, db…; ^ là mũ)")
    sp.add_argument("expr", nargs="+")
    sp = add("stats", cmd_stats, "thống kê các lượt làm")
    sp.add_argument("slug")
    sp = add("notes", cmd_notes, "in ghi chú của đề (notes.md) + ghi chú theo câu + câu đến hạn ôn")
    sp.add_argument("slug")
    sp = add("pin", cmd_pin, "ghim 📌 câu (lưu vào trang Câu đã ghim + ôn ngay hôm nay): qj pin <slug> <id…> [--undo]")
    sp.add_argument("slug")
    sp.add_argument("qids", nargs="+")
    sp.add_argument("--undo", action="store_true", help="bỏ ghim")
    sp = add("pins", cmd_pins, "liệt kê các câu đã ghim của đề")
    sp.add_argument("slug")
    sp = add("regrade", cmd_regrade, "chấm lại mọi lượt theo đáp án hiện tại")
    sp.add_argument("slug")
    sp = add("confirm", cmd_confirm, "xác nhận đáp án là đúng (chỉ người dùng)")
    sp.add_argument("slug")
    sp.add_argument("qids", nargs="*")
    sp.add_argument("--all", action="store_true")
    sp.add_argument("--undo", action="store_true")
    sp = add("pdf", cmd_pdf, "đọc PDF: info · text [-f A -l B] · render --page N --out <thư viện>/…/x.png [--dpi D] "
                             "[--crop X,Y,W,H]")
    sp.add_argument("action", choices=["info", "text", "render"])
    sp.add_argument("file")
    sp.add_argument("-f", "--first", type=int)
    sp.add_argument("-l", "--last", type=int)
    sp.add_argument("--page", type=int)
    sp.add_argument("--dpi", type=int, default=60)
    sp.add_argument("--crop")
    sp.add_argument("--out")
    sp = add("flag", cmd_flag, "gắn cờ nghi đáp án sai cho một câu")
    sp.add_argument("slug")
    sp.add_argument("qid")
    sp.add_argument("--note")
    sp.add_argument("--clear", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        proc.restore_env()
        proc.utf8_stdio()
    args = build_parser().parse_args(argv)
    try:
        code = args.fn(args)
    except UsageError as ex:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(ex)}, ensure_ascii=False))
        else:
            print(f"qj: {ex}", file=sys.stderr)
        code = 2
    if argv is None:
        sys.exit(code)
    return code
