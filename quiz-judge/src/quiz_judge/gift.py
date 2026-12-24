"""Đọc định dạng Moodle GIFT → dict đề (cùng cấu trúc quiz.toml).

Hỗ trợ: trắc nghiệm một/nhiều đáp án (kể cả trọng số %50%), Đúng/Sai, điền ngắn, điền số
(`#3.14:0.01`, `#1..5`, nhiều đáp án), ghép cặp (`=a -> b`), phản hồi `#...`, phản hồi chung `####...`,
tiêu đề `::...::`, chú thích `//`, `$CATEGORY`, ký tự thoát `\\~ \\= \\# \\{ \\} \\:`.
Câu tự luận `{}` và đoạn mô tả (không có `{}`) bị bỏ qua kèm cảnh báo.
"""
from __future__ import annotations

import re

_ESC = {"\\\\": "", "\\~": "", "\\=": "", "\\#": "", "\\{": "",
        "\\}": "", "\\:": "", "\\n": ""}
_UNESC = {"": "\\", "": "~", "": "=", "": "#", "": "{", "": "}",
          "": ":", "": "\n"}


def _protect(s: str) -> str:
    for k, v in _ESC.items():
        s = s.replace(k, v)
    return s


def _restore(s: str) -> str:
    for k, v in _UNESC.items():
        s = s.replace(k, v)
    return s.strip()


def _blocks(text: str) -> list[str]:
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("//")]
    raw = re.split(r"\n\s*\n", "\n".join(lines))
    out, cur = [], ""
    for b in raw:
        cur = f"{cur}\n\n{b}" if cur else b
        if cur.count("{") <= cur.count("}"):
            if cur.strip():
                out.append(cur.strip())
            cur = ""
    if cur.strip():
        out.append(cur.strip())
    return out


def _weight(body: str) -> tuple[float | None, str]:
    m = re.match(r"\s*%(-?\d+(?:\.\d+)?)%", body)
    if m:
        return float(m[1]) / 100, body[m.end():]
    return None, body


def _feedback(body: str) -> tuple[str, str]:
    if "#" in body:
        a, fb = body.split("#", 1)
        return a, fb
    return body, ""


def _num_answer(spec: str) -> dict:
    w, spec = _weight(spec)
    spec, fb = _feedback(spec)
    spec = spec.strip()
    a: dict = {}
    if ".." in spec:
        lo, hi = (float(x) for x in spec.split("..", 1))
        a = {"value": (lo + hi) / 2, "tol": abs(hi - lo) / 2}
    elif ":" in spec:
        v, t = spec.split(":", 1)
        a = {"value": float(v), "tol": abs(float(t))}
    else:
        a = {"value": float(spec)}
    if w is not None:
        a["fraction"] = max(0.0, w)
    if fb.strip():
        a["feedback"] = _restore(fb)
    return a


def _parse_answers(b: str, q: dict, warnings: list[str], label: str) -> bool:
    b = b.strip()
    if "####" in b:
        b, general = b.split("####", 1)
        q["explanation"] = _restore(general)
        b = b.strip()
    if not b:
        warnings.append(f"{label}: câu tự luận (không có đáp án) — bỏ qua")
        return False
    if b.startswith("#"):
        body = b[1:].strip()
        specs = [s for s in re.split(r"(?==)", body) if s.strip()] if body.startswith("=") else [body]
        q["type"] = "numeric"
        q["answers"] = [_num_answer(s.lstrip("=")) for s in specs]
        if not any(a.get("fraction", 1) == 1 for a in q["answers"]):
            q["answers"][0]["fraction"] = 1.0
        return True
    tf = re.fullmatch(r"(T|TRUE|F|FALSE)\s*(#.*)?", b, re.S | re.I)
    if tf:
        truth = tf[1].upper().startswith("T")
        q["type"] = "single"
        q["options"] = [{"text": "Đúng", "correct": truth}, {"text": "Sai", "correct": not truth}]
        return True
    toks = [t for t in re.split(r"(?=[=~])", b) if t.strip()]
    if not toks or any(t[0] not in "=~" for t in toks):
        warnings.append(f"{label}: không hiểu phần đáp án “{_restore(b)[:60]}” — bỏ qua")
        return False
    parsed = []
    for t in toks:
        w, body = _weight(t[1:])
        body, fb = _feedback(body)
        parsed.append((t[0], w, _restore(body), _restore(fb)))
    if all(m == "=" for m, *_ in parsed) and any("->" in body for _, _, body, _ in parsed):
        pairs, distractors = [], []
        for _, _, body, _ in parsed:
            left, _, right = body.partition("->")
            if left.strip():
                pairs.append({"left": left.strip(), "right": right.strip()})
            elif right.strip():
                distractors.append(right.strip())
        q.update(type="matching", pairs=pairs)
        if distractors:
            q["distractors"] = distractors
        return True
    if all(m == "=" for m, *_ in parsed):
        q["type"] = "short"
        q["answers"] = []
        for _, w, body, fb in parsed:
            a = {"text": body}
            if w is not None:
                a["fraction"] = max(0.0, w)
            if fb:
                a["feedback"] = fb
            q["answers"].append(a)
        if not any(a.get("fraction", 1) == 1 for a in q["answers"]):
            q["answers"][0]["fraction"] = 1.0
        return True
    # trọng số mỗi phương án: "=" là 100%, "~%w%" là w, "~" là 0
    weights = [1.0 if m == "=" else (w if w is not None else 0.0) for m, w, _, _ in parsed]
    full = [i for i, w in enumerate(weights) if w >= 1 - 1e-9]
    opts = []
    for (m, w, body, fb), wt in zip(parsed, weights):
        o = {"text": body, "correct": wt > 0}
        if fb:
            o["feedback"] = fb
        opts.append(o)
    q["options"] = opts
    if len(full) == 1:
        # Moodle: một đáp án 100%, các phương án khác có thể được điểm từng phần
        q["type"] = "single"
        for i, (o, wt) in enumerate(zip(opts, weights)):
            o["correct"] = i == full[0]
            if i != full[0] and wt > 0:
                o["fraction"] = round(wt, 6)
    else:
        q["type"] = "multiple"
        if any(0 < w < 1 for w in weights) or any(w < 0 for w in weights):
            q["scoring"] = "partial"
    return True


def parse_gift(text: str, title: str = "Đề nhập từ GIFT") -> tuple[dict, list[str]]:
    warnings: list[str] = []
    questions = []
    for n, block in enumerate(_blocks(_protect(text)), 1):
        if block.startswith("$CATEGORY"):
            continue
        label = f"khối #{n}"
        q: dict = {"key_by": "doc"}
        m = re.match(r"::(.*?)::", block, re.S)
        if m:
            label += f" ({_restore(m[1])})"
            block = block[m.end():]
        start = block.find("{")
        end = block.rfind("}")
        if start < 0 or end < start:
            warnings.append(f"{label}: đoạn mô tả (không có đáp án) — bỏ qua")
            continue
        before, ans, after = block[:start], block[start + 1:end], block[end + 1:]
        before = re.sub(r"^\s*\[(markdown|html|plain|moodle)\]", "", before)
        text_ = _restore(before) + (" _____ " + _restore(after) if after.strip() else "")
        q["text"] = text_.strip() or "(không có nội dung)"
        try:
            ok = _parse_answers(ans, q, warnings, label)
        except ValueError as e:
            warnings.append(f"{label}: lỗi đọc đáp án ({e}) — bỏ qua")
            ok = False
        if ok:
            q["id"] = f"c{len(questions) + 1}"
            questions.append(q)
    return {"title": title, "questions": questions}, warnings
