"""Dữ liệu cho trang quiz.html (tổng quan / làm bài / xem lại) — thuần Python, không cần Qt.

Đáp án không bao giờ nằm trong dữ liệu gửi cho trang làm bài; chỉ trang xem lại (sau khi chấm) mới có.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import library
from .grading import grade, key_text, response_text
from .library import Entry


def base_url(e: Entry) -> str:
    return Path(e.dir).resolve().as_uri() + "/"


def overview(e: Entry) -> dict:
    d = {"slug": e.slug, "title": e.title, "subject": e.subject, "valid": e.quiz is not None,
         "errors": e.errors, "base": base_url(e), "source": str(e.raw.get("source") or ""),
         "tags": list(e.raw.get("tags") or []) if isinstance(e.raw.get("tags"), list) else []}
    qz = e.quiz
    if not qz:
        return d
    types: dict[str, int] = {}
    for q in qz.questions:
        types[q.type] = types.get(q.type, 0) + 1
    st = library.stats(e)
    num = {q.id: i for i, q in enumerate(qz.questions, 1)}
    hard = [{"id": k, "n": num[k], **v} for k, v in st["per_question"].items()
            if k in num and v["correct"] < v["seen"]]
    hard.sort(key=lambda x: (x["correct"] / x["seen"], -x["seen"]))
    srs = e.srs()
    boxes = {b: 0 for b in range(1, 6)}
    for qid in num:
        if qid in srs:
            boxes[int(srs[qid].get("box", 1))] += 1
    d.update(n=len(qz.questions), points=round(qz.total_points, 3), time_limit_min=qz.time_limit_min,
             types=types, keys=e.key_summary(), flags=len(e.flags()), description=qz.description,
             stats={k: st[k] for k in ("attempts", "best", "last", "avg", "last_wrong")}, hard=hard[:8],
             due=len(e.due()), pinned=len(e.pinned()), boxes=boxes, unseen=len(num) - sum(boxes.values()),
             noted=len([k for k in e.qnotes() if k in num]), topics=topics(e, st))
    return d


def topics(e: Entry, st: dict | None = None) -> list[dict]:
    """Thống kê theo chủ đề (tags của câu): số câu, số lần làm, tỉ lệ đúng. Câu chưa gắn tag → không tính."""
    st = st or library.stats(e)
    per = st["per_question"]
    out: dict[str, dict] = {}
    for q in e.quiz.questions:
        for t in q.tags:
            d = out.setdefault(t, {"tag": t, "name": e.quiz.topics.get(t, ""), "n": 0, "seen": 0, "correct": 0})
            d["n"] += 1
            if q.id in per:
                d["seen"] += per[q.id]["seen"]
                d["correct"] += per[q.id]["correct"]
    rows = sorted(out.values(), key=lambda d: d["tag"])
    for d in rows:
        d["rate"] = round(100 * d["correct"] / d["seen"]) if d["seen"] else None
    return rows


def start(e: Entry, mode: str) -> dict:
    """mode: practice | exam | retry (câu sai của lượt gần nhất) | retry_from:<id lượt> | srs (câu đến hạn ôn)
    | pinned (các câu đã ghim) | tag:<chủ đề>."""
    qids = None
    if mode.startswith("tag:"):
        tag = mode[4:]
        qids = [q.id for q in e.quiz.questions if tag in q.tags]
        if not qids:
            raise ValueError(f"Không có câu nào thuộc chủ đề {tag}.")
        mode = "practice"
    elif mode == "srs":
        qids = e.due()
        if not qids:
            raise ValueError("Hôm nay không có câu nào đến hạn ôn. 🎉")
    elif mode == "pinned":
        qids = e.pinned()
        if not qids:
            raise ValueError("Chưa ghim câu nào — bấm 📌 Ghim ở một câu trong trang xem lại.")
    if mode.startswith("retry_from:"):
        a = e.attempt(mode.split(":", 1)[1])
        qids = [k for k, g in (a.get("result") or {}).get("items", {}).items() if g["status"] != "correct"]
        mode = "retry"
    elif mode == "retry":
        qids = library.stats(e)["last_wrong"]
    if mode == "retry":
        valid = {q.id for q in e.quiz.questions}
        qids = [q for q in (qids or []) if q in valid]
        if not qids:
            raise ValueError("Không còn câu sai để làm lại.")
    if mode not in ("practice", "exam", "retry", "srs", "pinned"):
        raise ValueError(f"chế độ không hợp lệ: {mode}")
    return library.new_attempt(e, mode, qids)


def _public(q, order) -> dict:
    d = {"id": q.id, "type": q.type, "text": q.text, "points": q.points}
    if q.type in ("single", "multiple"):
        idx = order or list(range(len(q.options)))
        d["options"] = [{"i": i, "text": q.options[i].text} for i in idx]
    elif q.type == "numeric":
        d["unit"] = q.unit
    elif q.type == "matching":
        d["lefts"] = [{"i": str(i), "text": p.left} for i, p in enumerate(q.pairs)]
        d["choices"] = order or q.choices()
    return d


def attempt_view(e: Entry, a: dict) -> dict:
    qs = []
    for qid in a["qids"]:
        try:
            qs.append(_public(e.quiz.question(qid), a["order"].get(qid)))
        except KeyError:
            continue
    started = datetime.fromisoformat(a["started"])
    return {"title": e.title, "mode": a["mode"], "base": base_url(e), "time_limit_sec": a["time_limit_sec"],
            "started_ms": int(started.timestamp() * 1000), "questions": qs,
            "responses": a.get("responses") or {}, "checked": a.get("checked") or {}}


def review_item(e: Entry, q, resp, g: dict, n: int, order=None, state: dict | None = None,
                notes: dict | None = None, srs: dict | None = None, pins: dict | None = None) -> dict:
    st = state if state is not None else e.state()
    notes = notes if notes is not None else e.qnotes()
    pins = pins if pins is not None else e.pins()
    srs = srs if srs is not None else e.srs()
    d = {"id": q.id, "n": n, "type": q.type, "text": q.text, "points": q.points, "grade": g,
         "explanation": q.explanation, "key_source": e.key_source(q, st),
         "flag": st.get("flags", {}).get(q.id), "key_text": key_text(q),
         "response_text": response_text(q, resp), "note": (notes.get(q.id) or {}).get("text", ""),
         "srs": srs.get(q.id), "pinned": q.id in pins, "pinned_at": (pins.get(q.id) or {}).get("at", "")}
    if q.type in ("single", "multiple"):
        chosen = set((g.get("detail") or {}).get("chosen") or [])
        idx = order if order and sorted(order) == list(range(len(q.options))) else list(range(len(q.options)))
        d["options"] = [{"i": i, "text": q.options[i].text, "correct": q.options[i].correct,
                         "chosen": i in chosen, "feedback": q.options[i].feedback} for i in idx]
    elif q.type == "matching":
        r = resp if isinstance(resp, dict) else {}
        d["pairs"] = [{"left": p.left, "right": p.right, "chosen": r.get(str(i)) or "",
                       "ok": (r.get(str(i)) or "").strip() == p.right.strip()} for i, p in enumerate(q.pairs)]
    return d


def check(e: Entry, a: dict, qid: str, resp) -> dict:
    """Luyện tập: chấm một câu, lưu vào lượt (chưa ghi đĩa). → mục xem lại của câu đó."""
    q = e.quiz.question(qid)
    g = grade(q, resp).to_dict()
    a.setdefault("responses", {})[qid] = resp
    n = a["qids"].index(qid) + 1 if qid in a["qids"] else 0
    item = review_item(e, q, resp, g, n, a["order"].get(qid))
    a.setdefault("checked", {})[qid] = item
    return item


def submit(e: Entry, a: dict, responses: dict, auto: bool = False) -> dict:
    merged = dict(responses or {})
    for qid, item in (a.get("checked") or {}).items():   # câu đã kiểm tra thì khoá câu trả lời
        merged[qid] = a["responses"].get(qid)
    library.finish_attempt(e, a, merged)
    a["late"] = bool(auto)
    a["checked"] = {}
    started = datetime.fromisoformat(a["started"])
    a["duration_sec"] = int((datetime.fromisoformat(a["finished"]) - started).total_seconds())
    a["srs_after"] = library.update_srs(e, a)
    e.save_attempt(a)
    return a


def review(e: Entry, a: dict) -> dict:
    st, notes, pins, srs = e.state(), e.qnotes(), e.pins(), e.srs()
    items = []
    res = a.get("result") or {"items": {}, "score": 0, "max": 0, "percent": 0}
    responses = library.current_responses(e.quiz, a)
    for n, qid in enumerate(a["qids"], 1):
        try:
            q = e.quiz.question(qid)
        except KeyError:
            continue
        resp = responses.get(qid)
        g = dict(res["items"].get(qid) or grade(q, resp).to_dict())
        if q.type in ("single", "multiple"):   # đánh dấu "đã chọn" theo chỉ số hiện tại
            g["detail"] = {**(g.get("detail") or {}), "chosen": (grade(q, resp).detail or {}).get("chosen", [])}
        items.append(review_item(e, q, resp, g, n, library.current_order(e.quiz, a, qid), st, notes, srs, pins))
    when = datetime.fromisoformat(a["finished"] or a["started"]).strftime("%H:%M %d/%m/%Y")
    return {"id": a["id"], "title": e.title, "mode": a["mode"], "base": base_url(e), "result": res,
            "items": items, "when": when, "duration": a.get("duration_sec") or 0, "late": a.get("late", False),
            "srs_after": a.get("srs_after") or {}}


def pinned_view(e: Entry) -> dict:
    """Trang con "📌 Câu đã ghim" của đề: đề + đáp án + giải thích + ghi chú + lịch ôn + số lần làm đúng."""
    d = {"slug": e.slug, "title": e.title, "base": base_url(e), "items": []}
    if e.quiz is None:
        return d
    st, notes, pins, srs = e.state(), e.qnotes(), e.pins(), e.srs()
    per = library.stats(e)["per_question"]
    blank = {"status": "blank", "score": 0, "max": 0, "detail": {}}
    for n, q in enumerate(e.quiz.questions, 1):
        if q.id in pins:
            it = review_item(e, q, None, blank, n, None, st, notes, srs, pins)
            it.update(seen=(per.get(q.id) or {}).get("seen", 0), correct=(per.get(q.id) or {}).get("correct", 0))
            d["items"].append(it)
    return d


def note_list(e: Entry) -> list[dict]:
    """Ghi chú theo câu, theo thứ tự trong đề (cho tab Ghi chú và bản xuất .md)."""
    if e.quiz is None:
        return []
    notes, srs = e.qnotes(), e.srs()
    out = []
    for n, q in enumerate(e.quiz.questions, 1):
        if q.id in notes:
            out.append({"id": q.id, "n": n, "text": q.text, "key": key_text(q), "note": notes[q.id]["text"],
                        "updated": notes[q.id].get("updated", ""), "srs": srs.get(q.id)})
    return out


def export_markdown(e: Entry) -> str:
    """Ghi chú chung + ghi chú theo câu (kèm đề và đáp án) → một file Markdown để in / ôn."""
    lines = [f"# {e.title}", ""]
    if e.subject:
        lines += [f"*Môn: {e.subject}*", ""]
    general = e.notes().strip()
    if general:
        lines += ["## Ghi chú", "", general, ""]
    items = note_list(e)
    if items:
        lines += ["## Ghi chú theo câu", ""]
    for it in items:
        lines += [f"### Câu {it['n']} ({it['id']})", "", it["text"].strip(), "", f"**Đáp án:** {it['key']}", "",
                  it["note"], ""]
    return "\n".join(lines)
