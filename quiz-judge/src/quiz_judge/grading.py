"""Chấm từng câu — thuần Python, không dùng LLM.

Câu trả lời (response) theo dạng:
- single   : chỉ số phương án (int, theo thứ tự trong quiz.toml), None = bỏ trống
- multiple : list[int]
- numeric  : chuỗi người dùng gõ ("80", "0,5", "1.2e-3", "3/4", "27.07 kOhm"…)
- short    : chuỗi
- matching : {"<chỉ số cặp>": "<vế phải đã chọn>"}
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import asdict, dataclass

from .model import Matching, Multiple, Numeric, Short, Single

STATUS_NAMES = {"correct": "Đúng", "partial": "Đúng một phần", "wrong": "Sai",
                "blank": "Bỏ trống", "invalid": "Không hợp lệ"}


@dataclass
class Grade:
    score: float
    max: float
    status: str          # correct | partial | wrong | blank | invalid
    message: str = ""    # phản hồi cho người làm
    detail: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _grade(q, fraction: float, message: str = "", detail: dict | None = None) -> Grade:
    fraction = max(0.0, min(1.0, fraction))
    if fraction >= 1 - 1e-9:
        status = "correct"
    elif fraction > 1e-9:
        status = "partial"
    else:
        status = "wrong"
    return Grade(round(q.points * fraction, 6), q.points, status, message, detail)


def _blank(q) -> Grade:
    return Grade(0.0, q.points, "blank")


# ---- số -----------------------------------------------------------------------------------------
_NUM = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
_POW10 = re.compile(r"(.+?)(?:\*|x|X|×|·)10\^\(?([+-]?\d+)\)?")


def _plain(s: str) -> float | None:
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")     # 1.234,5 (kiểu Việt)
        else:
            s = s.replace(",", "")                       # 1,234.5
    elif s.count(",") == 1:
        s = s.replace(",", ".")                          # 0,5 → 0.5 (dấu phẩy thập phân)
    elif s.count(",") > 1:
        s = s.replace(",", "")                           # 1,234,567
    if not _NUM.fullmatch(s):
        return None
    v = float(s)
    return v if math.isfinite(v) else None


def parse_number(raw: str) -> float | None:
    """Đọc số người dùng gõ. Hỗ trợ dấu phẩy thập phân, 1e-3, 1.5x10^-3, 10^6, phân số a/b."""
    s = unicodedata.normalize("NFKC", str(raw)).strip().replace("−", "-")
    s = re.sub(r"\s+", "", s)
    if not s:
        return None
    m = re.fullmatch(r"10\^\(?([+-]?\d+)\)?", s)
    if m:
        return 10.0 ** int(m[1])
    m = _POW10.fullmatch(s)
    if m:
        base = _plain(m[1])
        return None if base is None else base * 10.0 ** int(m[2])
    if s.count("/") == 1:
        a, b = (_plain(x) for x in s.split("/"))
        if a is None or b is None or b == 0:
            return None
        return a / b
    return _plain(s)


def split_unit(raw: str, unit: str) -> tuple[str, bool]:
    """Tách đơn vị ở cuối nếu khớp `unit` (không phân biệt hoa thường). → (phần số, có_đơn_vị)."""
    s = str(raw).strip()
    u = (unit or "").strip()
    if u:
        for suf in (f"[{u}]", f"({u})", u):
            if s.casefold().endswith(suf.casefold()):
                return s[: len(s) - len(suf)].strip(), True
    return s, False


def within(x: float, a) -> bool:
    eps = 1e-9 * max(1.0, abs(a.value))
    if a.tol is None and a.tol_rel is None:
        return abs(x - a.value) <= eps
    ok = False
    if a.tol is not None:
        ok |= abs(x - a.value) <= a.tol + eps
    if a.tol_rel is not None:
        ok |= abs(x - a.value) <= a.tol_rel * abs(a.value) + eps
    return ok


def grade_numeric(q: Numeric, resp) -> Grade:
    if resp is None or not str(resp).strip():
        return _blank(q)
    body, has_unit = split_unit(str(resp), q.unit)
    if q.require_unit and not has_unit:
        return Grade(0.0, q.points, "invalid", f"Thiếu đơn vị ({q.unit}).")
    x = parse_number(body)
    if x is None:
        hint = f" (đơn vị của câu này: {q.unit})" if q.unit else ""
        return Grade(0.0, q.points, "invalid", f"Không đọc được số từ “{resp}”{hint}.")
    best = None
    for a in q.answers:
        if within(x, a) and (best is None or a.fraction > best.fraction):
            best = a
    if best is None:
        return _grade(q, 0.0, detail={"value": x})
    return _grade(q, best.fraction, best.feedback, {"value": x})


# ---- chuỗi ----------------------------------------------------------------------------------------
def strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalize(s: str, q: Short, keep_case: bool = False) -> str:
    s = unicodedata.normalize("NFC", str(s)).strip()
    s = re.sub(r"\s+", " ", s)
    if q.ignore_spaces:
        s = re.sub(r"\s+", "", s)
    if q.ignore_accents:
        s = unicodedata.normalize("NFC", strip_accents(s))
    if not q.case_sensitive and not keep_case:
        s = s.casefold()
    return s


def grade_short(q: Short, resp) -> Grade:
    if resp is None or not str(resp).strip():
        return _blank(q)
    got = normalize(resp, q)
    # regex: thử trên chuỗi gốc (chỉ gộp khoảng trắng) lẫn chuỗi đã chuẩn hoá theo các tuỳ chọn ignore_*
    plain = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(resp)).strip())
    variants = {plain, normalize(resp, q, keep_case=True)}
    flags = 0 if q.case_sensitive else re.IGNORECASE
    best = None
    for a in q.answers:
        if a.text is not None:
            ok = normalize(a.text, q) == got
        else:
            pats = {a.regex}
            if q.ignore_accents or q.ignore_spaces:   # mẫu cũng chuẩn hoá như chuỗi (chỉ đụng ký tự literal)
                p = strip_accents(a.regex) if q.ignore_accents else a.regex
                pats.add(re.sub(r"(?<!\\) ", "", p) if q.ignore_spaces else p)
            ok = False
            for pat in pats:
                try:
                    if any(re.fullmatch(pat, v, flags) for v in variants):
                        ok = True
                        break
                except re.error:
                    continue
        if ok and (best is None or a.fraction > best.fraction):
            best = a
    if best is None:
        return _grade(q, 0.0)
    return _grade(q, best.fraction, best.feedback)


# ---- trắc nghiệm ----------------------------------------------------------------------------------
def _index(v, n: int) -> int | None:
    try:
        i = int(v)
    except (TypeError, ValueError):
        return None
    return i if 0 <= i < n else None


def grade_single(q: Single, resp) -> Grade:
    if resp is None or resp == "":
        return _blank(q)
    i = _index(resp, len(q.options))
    if i is None:
        return Grade(0.0, q.points, "invalid", "Phương án không tồn tại.")
    o = q.options[i]
    return _grade(q, 1.0 if o.correct else (o.fraction or 0.0), o.feedback, {"chosen": [i]})


def grade_multiple(q: Multiple, resp) -> Grade:
    if not resp:
        return _blank(q)
    chosen = sorted({i for i in (_index(v, len(q.options)) for v in resp) if i is not None})
    if not chosen:
        return Grade(0.0, q.points, "invalid", "Phương án không tồn tại.")
    right = {i for i, o in enumerate(q.options) if o.correct}
    wrong = set(range(len(q.options))) - right
    rs, ws = len(right & set(chosen)), len(wrong & set(chosen))
    if q.scoring == "all_or_nothing":
        f = 1.0 if set(chosen) == right else 0.0
    elif q.scoring == "partial":
        f = rs / len(right) - (ws / len(wrong) if wrong else 0.0)
    else:  # right_minus_wrong
        f = (rs - ws) / len(right)
    fb = "\n".join(q.options[i].feedback for i in chosen if q.options[i].feedback)
    return _grade(q, f, fb, {"chosen": chosen, "right": rs, "wrong": ws, "need": len(right)})


def grade_matching(q: Matching, resp) -> Grade:
    if not isinstance(resp, dict) or not any(str(v).strip() for v in resp.values()):
        return _blank(q)
    ok = []
    for i, p in enumerate(q.pairs):
        got = resp.get(str(i), resp.get(i))
        ok.append(got is not None and str(got).strip() == p.right.strip())
    n = sum(ok)
    if q.scoring == "all_or_nothing":
        f = 1.0 if n == len(ok) else 0.0
    else:
        f = n / len(ok)
    return _grade(q, f, "", {"pairs_ok": ok})


GRADERS = {"single": grade_single, "multiple": grade_multiple, "numeric": grade_numeric,
           "short": grade_short, "matching": grade_matching}


def grade(q, resp) -> Grade:
    return GRADERS[q.type](q, resp)


def grade_all(quiz, responses: dict, qids: list[str] | None = None) -> dict:
    """Chấm một lượt làm. → {"score", "max", "percent", "items": {qid: Grade.to_dict()}}"""
    qids = qids or [q.id for q in quiz.questions]
    items, score, mx = {}, 0.0, 0.0
    for qid in qids:
        try:
            q = quiz.question(qid)
        except KeyError:
            continue
        g = grade(q, responses.get(qid))
        items[qid] = g.to_dict()
        score += g.score
        mx += g.max
    return {"score": round(score, 4), "max": round(mx, 4),
            "percent": round(100 * score / mx, 1) if mx else 0.0, "items": items}


# ---- hiển thị đáp án ---------------------------------------------------------------------------
def _fmt_num(v: float) -> str:
    return f"{v:.10g}"


def question_text(q) -> str:
    """Đề bài của một câu ở dạng chữ (thứ tự phương án như trong đề, khớp chữ cái của key_text)."""
    lines = [q.text.strip()]
    if q.type in ("single", "multiple"):
        lines += [f"{chr(65 + i)}. {o.text}" for i, o in enumerate(q.options)]
    elif q.type == "matching":
        lines.append("Ghép: " + "; ".join(p.left for p in q.pairs))
        lines.append("Với: " + "; ".join(dict.fromkeys([*(p.right for p in q.pairs), *q.distractors])))
    elif q.type == "numeric" and q.unit:
        lines.append(f"(đơn vị: {q.unit})")
    return "\n".join(lines)


def key_text(q) -> str:
    """Đáp án dạng Markdown ngắn (dùng cho trang xem lại, CLI, ngữ cảnh gửi Claude)."""
    if q.type in ("single", "multiple"):
        return "; ".join(f"{chr(65 + i)}. {o.text}" for i, o in enumerate(q.options) if o.correct)
    if q.type == "numeric":
        parts = []
        for a in q.answers:
            if a.fraction <= 0:      # đáp án "bẫy" chỉ để phản hồi lỗi hay gặp
                continue
            s = _fmt_num(a.value) + (f" {q.unit}" if q.unit else "")
            tol = []
            if a.tol:
                tol.append(f"±{_fmt_num(a.tol)}")
            if a.tol_rel:
                tol.append(f"±{_fmt_num(a.tol_rel * 100)}%")
            if tol:
                s += f" ({' hoặc '.join(tol)})"
            if a.fraction < 1:
                s += f" — {a.fraction * 100:g}% điểm"
            parts.append(s)
        return "; ".join(parts)
    if q.type == "short":
        parts = []
        for a in q.answers:
            if a.fraction <= 0:
                continue
            s = a.text if a.text is not None else f"/{a.regex}/"
            if a.fraction < 1:
                s += f" — {a.fraction * 100:g}% điểm"
            parts.append(s)
        return " · ".join(parts)
    if q.type == "matching":
        return "; ".join(f"{p.left} → {p.right}" for p in q.pairs)
    return ""


def response_text(q, resp) -> str:
    """Câu trả lời của người làm, dạng chữ."""
    if resp is None or resp == "" or resp == [] or resp == {}:
        return "(bỏ trống)"
    if q.type == "single":
        i = _index(resp, len(q.options))
        return f"{chr(65 + i)}. {q.options[i].text}" if i is not None else str(resp)
    if q.type == "multiple":
        idx = [i for i in (_index(v, len(q.options)) for v in resp) if i is not None]
        return "; ".join(f"{chr(65 + i)}. {q.options[i].text}" for i in sorted(idx))
    if q.type == "matching" and isinstance(resp, dict):
        return "; ".join(f"{p.left} → {resp.get(str(i)) or '…'}" for i, p in enumerate(q.pairs))
    return str(resp)
