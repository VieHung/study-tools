"""Thư viện đề trên đĩa.

<thư viện>/<slug>/
  quiz.toml            đề + đáp án (sửa tay bằng VS Code hoặc do Claude soạn)
  images/              ảnh dùng trong đề (Markdown `![](images/x.png)`)
  notes.md             ghi chú chung của đề (người dùng; Claude được viết thêm tờ ôn tập)
  .qj/state.json       đáp án người dùng đã xác nhận {qid: hash} + câu bị báo sai — chỉ app/CLI ghi
  .qj/notes.json       ghi chú theo câu
  .qj/srs.json         lịch ôn tập ngắt quãng (hộp Leitner) theo câu
  .qj/pins.json        câu đã ghim 📌 {qid: {"at"}} — lưu riêng, làm bài / ôn tập / chấm lại không đụng tới
  .qj/attempts/*.json  các lượt làm (câu trả lời + kết quả chấm)
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import tomllib
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import tomli_w
from pydantic import ValidationError

from . import proc
from .config import Settings
from .grading import grade_all, strip_accents
from .model import Quiz, format_errors

QUIZ_FILE = "quiz.toml"


def library_root() -> Path:
    env = os.environ.get("QJ_HOME")
    if env:
        return Path(env).expanduser()
    s = Settings.load()
    return Path(s.library_root).expanduser() if s.library_root else Settings.default_library()


def slugify(s: str) -> str:
    s = strip_accents(unicodedata.normalize("NFC", s)).lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60] or "de"


def valid_slug(s: str) -> bool:
    return re.fullmatch(r"[a-z0-9][a-z0-9._-]*", s) is not None


def key_hash(q) -> str:
    """Băm phần đề + đáp án của một câu (bỏ giải thích/điểm/key_by): đổi đề hay đáp án → mất xác nhận."""
    d = q.model_dump(exclude={"explanation", "points", "key_by", "tags", "origin"})
    for o in d.get("options", []) or []:
        o.pop("feedback", None)
    for a in d.get("answers", []) or []:
        a.pop("feedback", None)
    return hashlib.sha1(json.dumps(d, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


@dataclass
class Entry:
    slug: str
    dir: Path
    raw: dict = field(default_factory=dict)
    quiz: Quiz | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def path(self) -> Path:
        return self.dir / QUIZ_FILE

    @property
    def title(self) -> str:
        if self.quiz:
            return self.quiz.title
        return str(self.raw.get("title") or self.slug)

    @property
    def subject(self) -> str:
        return self.quiz.subject if self.quiz else str(self.raw.get("subject") or "")

    # ---- trạng thái ---------------------------------------------------------------------
    @property
    def state_file(self) -> Path:
        return self.dir / ".qj" / "state.json"

    def state(self) -> dict:
        try:
            d = json.loads(self.state_file.read_text(encoding="utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self, d: dict) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        proc.replace_file(tmp, self.state_file)

    def key_source(self, q, state: dict | None = None) -> str:
        """user (đã xác nhận, đáp án chưa đổi) | doc | claude"""
        st = state if state is not None else self.state()
        if st.get("confirmed", {}).get(q.id) == key_hash(q):
            return "user"
        return q.key_by

    def key_summary(self) -> dict:
        out = {"user": 0, "doc": 0, "claude": 0}
        if self.quiz:
            st = self.state()
            for q in self.quiz.questions:
                out[self.key_source(q, st)] += 1
        return out

    def confirm(self, qid: str, on: bool = True) -> None:
        q = self.quiz.question(qid)
        st = self.state()
        conf = st.setdefault("confirmed", {})
        if on:
            conf[qid] = key_hash(q)
            st.setdefault("flags", {}).pop(qid, None)
        else:
            conf.pop(qid, None)
        self._save_state(st)

    def flag(self, qid: str, note: str | None) -> None:
        self.quiz.question(qid)
        st = self.state()
        flags = st.setdefault("flags", {})
        if note:
            flags[qid] = note
            st.setdefault("confirmed", {}).pop(qid, None)
        else:
            flags.pop(qid, None)
        self._save_state(st)

    def flags(self) -> dict:
        return self.state().get("flags", {})

    # ---- lượt làm ---------------------------------------------------------------------------
    @property
    def attempts_dir(self) -> Path:
        return self.dir / ".qj" / "attempts"

    def attempts(self) -> list[dict]:
        out = []
        if self.attempts_dir.is_dir():
            for f in sorted(self.attempts_dir.glob("*.json")):
                try:
                    out.append(json.loads(f.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    continue
        return out

    def attempt(self, aid: str) -> dict:
        return json.loads((self.attempts_dir / f"{aid}.json").read_text(encoding="utf-8"))

    def save_attempt(self, a: dict) -> None:
        self.attempts_dir.mkdir(parents=True, exist_ok=True)
        f = self.attempts_dir / f"{a['id']}.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
        proc.replace_file(tmp, f)

    def delete_attempt(self, aid: str) -> None:
        (self.attempts_dir / f"{aid}.json").unlink(missing_ok=True)

    # ---- ghi chú ------------------------------------------------------------------------------
    @property
    def notes_file(self) -> Path:
        """Ghi chú chung của đề (Markdown, sửa được bằng VS Code; Claude đọc/viết thêm được)."""
        return self.dir / NOTES_FILE

    def notes(self) -> str:
        try:
            return self.notes_file.read_text(encoding="utf-8")
        except OSError:
            return ""

    def save_notes(self, text: str) -> None:
        if not text.strip() and not self.notes_file.exists():
            return
        _atomic_write(self.notes_file, text)

    @property
    def qnotes_file(self) -> Path:
        return self.dir / ".qj" / "notes.json"

    def qnotes(self) -> dict:
        """Ghi chú theo câu {qid: {"text", "updated"}}."""
        return _read_json(self.qnotes_file)

    def set_qnote(self, qid: str, text: str) -> None:
        d = self.qnotes()
        if text.strip():
            d[qid] = {"text": text.strip(), "updated": datetime.now().isoformat(timespec="seconds")}
        else:
            d.pop(qid, None)
        _atomic_write(self.qnotes_file, json.dumps(d, ensure_ascii=False, indent=1))

    # ---- ôn tập ngắt quãng (Leitner) ------------------------------------------------------------
    @property
    def srs_file(self) -> Path:
        return self.dir / ".qj" / "srs.json"

    def srs(self) -> dict:
        """{qid: {"box": 1..5, "due": "YYYY-MM-DD", "last": "YYYY-MM-DD", "streak": n}}"""
        return _read_json(self.srs_file)

    def _save_srs(self, d: dict) -> None:
        _atomic_write(self.srs_file, json.dumps(d, ensure_ascii=False, indent=1))

    def due(self, today: date | None = None) -> list[str]:
        """Các câu (còn trong đề) đến hạn ôn, theo thứ tự trong đề."""
        today = today or date.today()
        s = self.srs()
        ids = [q.id for q in self.quiz.questions] if self.quiz else []
        return [qid for qid in ids if qid in s and s[qid].get("due", "") <= today.isoformat()]

    # ---- câu đã ghim 📌 (trang "Câu đã ghim" của đề) -------------------------------------------
    @property
    def pins_file(self) -> Path:
        return self.dir / ".qj" / "pins.json"

    def pins(self) -> dict:
        """{qid: {"at": "YYYY-MM-DDTHH:MM:SS"}} — bền, chỉ đổi khi người dùng ghim / bỏ ghim.
        Bản cũ lưu cờ "pinned" trong srs.json (bị mất mỗi lần chấm bài) → tự chuyển sang pins.json."""
        p = _read_json(self.pins_file)
        s = self.srs()
        legacy = [qid for qid, v in s.items() if isinstance(v, dict) and v.get("pinned")]
        if legacy:
            now = datetime.now().isoformat(timespec="seconds")
            for qid in legacy:
                p.setdefault(qid, {"at": now})
                s[qid].pop("pinned", None)
            self._save_pins(p)
            self._save_srs(s)
        return p

    def _save_pins(self, d: dict) -> None:
        _atomic_write(self.pins_file, json.dumps(d, ensure_ascii=False, indent=1))

    def pinned(self) -> list[str]:
        """Các câu (còn trong đề) đã ghim, theo thứ tự trong đề."""
        p = self.pins()
        return [q.id for q in self.quiz.questions if q.id in p] if self.quiz else []

    def pin(self, qid: str, on: bool = True, today: date | None = None) -> None:
        """📌 Ghim: lưu câu vào trang "Câu đã ghim" (bền) và đưa vào ôn ngay hôm nay (hộp 1).
        Bỏ ghim: xoá khỏi trang; lịch ôn đã có giữ nguyên (câu chỉ được ghim, chưa từng làm → bỏ khỏi lịch)."""
        today = today or date.today()
        p, s = self.pins(), self.srs()
        if on:
            p.setdefault(qid, {"at": datetime.now().isoformat(timespec="seconds")})
            s[qid] = {**s.get(qid, {}), "box": 1, "due": today.isoformat()}
        else:
            p.pop(qid, None)
            if qid in s and "last" not in s[qid]:
                s.pop(qid)
        self._save_pins(p)
        self._save_srs(s)

NOTES_FILE = "notes.md"
INTERVALS = {1: 1, 2: 2, 3: 4, 4: 8, 5: 16}   # hộp Leitner → số ngày tới lần ôn sau


def _read_json(f: Path) -> dict:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _atomic_write(f: Path, text: str) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    proc.replace_file(tmp, f)


def update_srs(e: Entry, a: dict, today: date | None = None) -> dict:
    """Cập nhật lịch ôn sau một lượt đã chấm: đúng → lên hộp (lần đầu đúng: hộp 3), chưa đúng → về hộp 1.
    → {qid: hộp mới}"""
    today = today or date.today()
    s = e.srs()
    changed = {}
    for qid, g in ((a.get("result") or {}).get("items") or {}).items():
        cur = s.get(qid)
        ok = g["status"] == "correct"
        if cur is None:
            box = 3 if ok else 1
        else:
            box = min(5, int(cur.get("box", 1)) + 1) if ok else 1
        streak = (int(cur.get("streak", 0)) + 1 if cur else 1) if ok else 0
        s[qid] = {"box": box, "due": (today + timedelta(days=INTERVALS[box])).isoformat(),
                  "last": today.isoformat(), "streak": streak}
        changed[qid] = box
    e._save_srs(s)
    return changed


def load_dir(d: Path) -> Entry:
    e = Entry(d.name, d)
    try:
        e.raw = tomllib.loads(e.path.read_text(encoding="utf-8"))
    except OSError as ex:
        e.errors = [f"không đọc được {QUIZ_FILE}: {ex}"]
        return e
    except tomllib.TOMLDecodeError as ex:
        e.errors = [f"{QUIZ_FILE} sai cú pháp TOML: {ex}"]
        return e
    try:
        e.quiz = Quiz.model_validate(json.loads(json.dumps(e.raw)))
    except ValidationError as ex:
        e.errors = format_errors(ex, e.raw)
    return e


def seed_first_run() -> None:
    """Bản đóng gói, lần đầu chạy (chưa có thư mục thư viện): chép các đề mẫu để có cái mà thử."""
    src = proc.bundle_dir()
    root = library_root()
    if src is None or root.exists() or not (src / "seed").is_dir():
        return
    for d in sorted((src / "seed").iterdir()):
        if (d / QUIZ_FILE).is_file():
            shutil.copytree(d, root / d.name)


def get(slug: str) -> Entry:
    d = library_root() / slug
    if not (d / QUIZ_FILE).is_file():
        raise KeyError(slug)
    return load_dir(d)


def list_all() -> list[Entry]:
    root = library_root()
    if not root.is_dir():
        return []
    out = [load_dir(d) for d in sorted(root.iterdir())
           if d.is_dir() and not d.name.startswith(".") and (d / QUIZ_FILE).is_file()]
    return sorted(out, key=lambda e: (e.subject.casefold(), e.title.casefold()))


# ---- ghi / tạo đề ---------------------------------------------------------------------------------
_Q_ORDER = ["id", "type", "points", "key_by", "tags", "origin", "text", "options", "scoring", "answers", "unit", "require_unit",
            "case_sensitive", "ignore_spaces", "ignore_accents", "pairs", "distractors", "explanation"]
_TOP_ORDER = ["title", "subject", "source", "tags", "description", "time_limit_min", "shuffle_options",
              "shuffle_questions", "topics", "questions"]


def _ordered(d: dict, order: list[str]) -> dict:
    out = {k: d[k] for k in order if k in d}
    out.update({k: v for k, v in d.items() if k not in out})
    return out


def dumps_quiz(raw: dict) -> str:
    raw = _ordered(dict(raw), _TOP_ORDER)
    raw["questions"] = [_ordered(dict(q), _Q_ORDER) for q in raw.get("questions", [])]
    return tomli_w.dumps(raw, multiline_strings=True)


def write_quiz(d: Path, raw: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    f = d / QUIZ_FILE
    tmp = f.with_suffix(".tmp")
    tmp.write_text(dumps_quiz(raw), encoding="utf-8")
    proc.replace_file(tmp, f)


def validate_raw(raw: dict) -> list[str]:
    try:
        Quiz.model_validate(json.loads(json.dumps(raw)))
    except ValidationError as ex:
        return format_errors(ex, raw)
    return []


def read_source(path: Path) -> tuple[dict, list[str], Path | None]:
    """Đọc bản nháp: thư mục (có quiz.toml), file .toml, .json hoặc .gift/.txt (GIFT).
    → (raw, cảnh báo, thư mục chứa images/ nếu có)"""
    from .gift import parse_gift
    if path.is_dir():
        f = path / QUIZ_FILE
        if not f.is_file():
            raise ValueError(f"{path} không có {QUIZ_FILE}")
        return tomllib.loads(f.read_text(encoding="utf-8")), [], path
    suf = path.suffix.lower()
    text = path.read_text(encoding="utf-8")
    if suf == ".toml":
        return tomllib.loads(text), [], path.parent
    if suf == ".json":
        return json.loads(text), [], path.parent
    if suf in (".gift", ".txt"):
        raw, warns = parse_gift(text, title=path.stem)
        return raw, warns, None
    raise ValueError(f"không hỗ trợ định dạng {suf} (dùng thư mục, .toml, .json, .gift)")


def create(slug: str, raw: dict, images_from: Path | None = None, overwrite: bool = False) -> Entry:
    if not valid_slug(slug):
        raise ValueError(f"slug “{slug}” không hợp lệ (chữ thường, số, - _ .)")
    errs = validate_raw(raw)
    if errs:
        raise ValueError("đề chưa hợp lệ:\n" + "\n".join(f"- {e}" for e in errs))
    Quiz.model_validate(raw)  # điền id còn thiếu (c1, c2…) vào raw trước khi ghi → id ổn định
    d = library_root() / slug
    if d.exists() and not overwrite:
        raise ValueError(f"đề “{slug}” đã có (thêm --force để ghi đè quiz.toml)")
    write_quiz(d, raw)
    if images_from is not None and (images_from / "images").is_dir():
        src = (images_from / "images").resolve()
        dst = (d / "images").resolve()
        if src != dst:
            shutil.copytree(src, dst, dirs_exist_ok=True)
    return load_dir(d)


# ---- lượt làm -------------------------------------------------------------------------------------
# Phương án phụ thuộc vị trí (“Tất cả các đáp án trên…”) giữ nguyên chỗ; câu Đúng/Sai hoặc có phương án
# nhắc tới chữ cái khác (“A và B đều đúng”) thì không trộn.
_PINNED = re.compile(r"tất cả|cả .{0,30}đều|không có (đáp án|phương án|câu)|(đáp án|phương án|câu) (nào )?(ở )?trên"
                     r"|all of the above|none of the above|both of the above", re.I)
_LETTER_REF = re.compile(r"\b[A-F]\s*(,|và|hoặc|and|or|&)\s*[A-F]\b")
_TRUE_FALSE = ({"đúng", "sai"}, {"true", "false"}, {"t", "f"})


def shuffle_options(q, rng: random.Random) -> list[int]:
    idx = list(range(len(q.options)))
    texts = [o.text.strip().rstrip(".").casefold() for o in q.options]
    if set(texts) in _TRUE_FALSE or any(_LETTER_REF.search(o.text) for o in q.options):
        return idx
    free = [i for i in idx if not _PINNED.search(q.options[i].text)]
    perm = free[:]
    rng.shuffle(perm)
    it = iter(perm)
    return [next(it) if i in free else i for i in idx]


def new_attempt(e: Entry, mode: str, qids: list[str] | None = None, seed: int | None = None) -> dict:
    """mode: practice (chấm từng câu) | exam (thi thử, nộp một lần) | retry (làm lại câu sai)."""
    qz = e.quiz
    rng = random.Random(seed)
    ids = qids or [q.id for q in qz.questions]
    if qz.shuffle_questions:
        rng.shuffle(ids)
    order, snap = {}, {}
    for qid in ids:
        q = qz.question(qid)
        if q.type in ("single", "multiple"):
            order[qid] = shuffle_options(q, rng) if qz.shuffle_options else list(range(len(q.options)))
            snap[qid] = [o.text.strip() for o in q.options]
        elif q.type == "matching":
            snap[qid] = [p.left.strip() for p in q.pairs]
            ch = q.choices()
            rng.shuffle(ch)
            order[qid] = ch
    now = datetime.now()
    return {
        "id": now.strftime("%Y%m%d-%H%M%S-") + f"{rng.randrange(16**4):04x}",
        "slug": e.slug, "mode": mode, "started": now.isoformat(timespec="seconds"), "finished": None,
        "time_limit_sec": qz.time_limit_min * 60 if mode == "exam" else 0,
        "qids": ids, "order": order, "snap": snap, "responses": {}, "checked": {}, "result": None,
    }


def _index_map(q, old: list[str] | None) -> dict[int, int] | None:
    """Chỉ số phương án / cặp lúc làm bài → chỉ số hiện tại (theo nội dung). None = không có ảnh chụp."""
    if old is None:
        return None
    now = [o.text.strip() for o in q.options] if q.type in ("single", "multiple") else [p.left.strip() for p in q.pairs]
    return {i: now.index(t) for i, t in enumerate(old) if t in now}


def current_responses(quiz, a: dict) -> dict:
    """Câu trả lời của một lượt, ánh xạ sang thứ tự phương án/cặp hiện tại của đề (đề có thể đã sửa)."""
    out = {}
    snap = a.get("snap") or {}
    for qid, resp in (a.get("responses") or {}).items():
        try:
            q = quiz.question(qid)
        except KeyError:
            continue
        m = _index_map(q, snap.get(qid))
        if m is None or resp is None:
            out[qid] = resp
        elif q.type == "single":
            out[qid] = m.get(int(resp)) if str(resp).lstrip("-").isdigit() else resp
        elif q.type == "multiple":
            out[qid] = [m[int(i)] for i in resp if str(i).isdigit() and int(i) in m]
        elif q.type == "matching" and isinstance(resp, dict):
            out[qid] = {str(m[int(k)]): v for k, v in resp.items() if str(k).isdigit() and int(k) in m}
        else:
            out[qid] = resp
    return out


def current_order(quiz, a: dict, qid: str):
    """Thứ tự hiển thị phương án của lượt làm, theo chỉ số hiện tại (bỏ qua nếu đề đã đổi số phương án)."""
    order = (a.get("order") or {}).get(qid)
    if not order:
        return order
    try:
        q = quiz.question(qid)
    except KeyError:
        return None
    if q.type == "matching":
        return order
    m = _index_map(q, (a.get("snap") or {}).get(qid))
    if m is None:
        return order
    new = [m[i] for i in order if i in m]
    return new if sorted(new) == list(range(len(q.options))) else None


def finish_attempt(e: Entry, a: dict, responses: dict) -> dict:
    a["responses"] = responses
    a["finished"] = datetime.now().isoformat(timespec="seconds")
    a["result"] = grade_all(e.quiz, responses, a["qids"])
    return a


def regrade(e: Entry) -> int:
    """Chấm lại mọi lượt đã nộp theo đáp án hiện tại (sau khi sửa đáp án). → số lượt."""
    n = 0
    for a in e.attempts():
        if a.get("result") is not None:
            a["result"] = grade_all(e.quiz, current_responses(e.quiz, a), a["qids"])
            e.save_attempt(a)
            n += 1
    return n


def stats(e: Entry) -> dict:
    done = [a for a in e.attempts() if a.get("result")]
    per: dict[str, list[int]] = {}
    for a in done:
        for qid, g in a["result"]["items"].items():
            r = per.setdefault(qid, [0, 0])
            r[1] += 1
            if g["status"] == "correct":
                r[0] += 1
    pcts = [a["result"]["percent"] for a in done]
    last_wrong = []
    if done:
        last_wrong = [qid for qid, g in done[-1]["result"]["items"].items() if g["status"] != "correct"]
    return {
        "attempts": len(done), "best": max(pcts) if pcts else None, "last": pcts[-1] if pcts else None,
        "avg": round(sum(pcts) / len(pcts), 1) if pcts else None,
        "per_question": {k: {"correct": v[0], "seen": v[1]} for k, v in per.items()},
        "last_wrong": last_wrong,
    }
