"""Định dạng một đề (quiz.toml) — 5 dạng câu hỏi, kiểm tra chặt để bắt lỗi soạn đề sớm.

Dạng câu hỏi (trường `type`):
- `single`   — một đáp án đúng (radio). Đúng/Sai cũng là dạng này với 2 phương án.
- `multiple` — nhiều đáp án đúng (checkbox), `scoring` = all_or_nothing | partial | right_minus_wrong.
- `numeric`  — điền số; mỗi đáp án có sai số tuyệt đối `tol` và/hoặc tương đối `tol_rel`; tùy chọn `unit`.
- `short`    — điền đáp án ngắn; so khớp sau chuẩn hoá (hoa/thường, khoảng trắng, dấu) hoặc `regex`.
- `matching` — ghép cặp trái → phải (dropdown), có thể thêm `distractors` (phương án nhiễu).

`key_by` cho biết đáp án lấy từ đâu: `doc` (có sẵn trong tài liệu gốc) hoặc `claude` (Claude tự giải).
Việc người dùng xác nhận đáp án KHÔNG nằm trong quiz.toml mà ở `.qj/state.json` (xem library.py).
"""
from __future__ import annotations

import re
from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

TYPES = ("single", "multiple", "numeric", "short", "matching")
TYPE_NAMES = {
    "single": "Một đáp án", "multiple": "Nhiều đáp án", "numeric": "Điền số",
    "short": "Điền ngắn", "matching": "Ghép cặp",
}


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Option(_M):
    text: str = Field(min_length=1)
    correct: bool = False
    fraction: float | None = Field(None, ge=0, le=1)   # chỉ câu single: điểm từng phần cho phương án chưa đúng hẳn
    feedback: str = ""


class _Q(_M):
    id: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_.-]+$")
    text: str = Field(min_length=1)
    points: float = Field(1.0, ge=0)
    key_by: Literal["doc", "claude"] = "claude"
    explanation: str = ""
    tags: list[str] = []      # chủ đề của câu (vd "c2-dft") — dùng cho thống kê / luyện theo chủ đề
    origin: str = ""          # câu gốc khi gom từ đề khác (vd "xlth-cuoiki-20241-phan1#c5")


def _check_options(opts: list[Option]) -> None:
    if len(opts) < 2:
        raise ValueError("cần ít nhất 2 phương án")
    texts = [o.text.strip() for o in opts]
    if len(set(texts)) != len(texts):
        raise ValueError("có phương án bị trùng nội dung")


class Single(_Q):
    type: Literal["single"]
    options: list[Option]

    @model_validator(mode="after")
    def _v(self):
        _check_options(self.options)
        n = sum(o.correct for o in self.options)
        if n != 1:
            raise ValueError(f"câu một đáp án phải có đúng 1 phương án correct = true (đang có {n})")
        if any(o.correct and o.fraction not in (None, 1) for o in self.options):
            raise ValueError("phương án correct = true luôn được trọn điểm (bỏ fraction hoặc để 1)")
        return self


class Multiple(_Q):
    type: Literal["multiple"]
    options: list[Option]
    scoring: Literal["all_or_nothing", "partial", "right_minus_wrong"] = "all_or_nothing"

    @model_validator(mode="after")
    def _v(self):
        _check_options(self.options)
        if not any(o.correct for o in self.options):
            raise ValueError("câu nhiều đáp án phải có ít nhất 1 phương án correct = true")
        if any(o.fraction is not None for o in self.options):
            raise ValueError("fraction của phương án chỉ dùng cho câu single (câu multiple dùng scoring)")
        return self


class NumAnswer(_M):
    value: float
    tol: float | None = Field(None, ge=0)        # sai số tuyệt đối
    tol_rel: float | None = Field(None, ge=0)    # sai số tương đối (0.01 = 1%)
    fraction: float = Field(1.0, ge=0, le=1)
    feedback: str = ""


class Numeric(_Q):
    type: Literal["numeric"]
    answers: list[NumAnswer] = Field(min_length=1)
    unit: str = ""
    require_unit: bool = False

    @model_validator(mode="after")
    def _v(self):
        if not any(a.fraction == 1 for a in self.answers):
            raise ValueError("cần ít nhất một đáp án có fraction = 1")
        if self.require_unit and not self.unit.strip():
            raise ValueError("require_unit = true nhưng chưa khai báo unit")
        return self


class TextAnswer(_M):
    text: str | None = None
    regex: str | None = None
    fraction: float = Field(1.0, ge=0, le=1)
    feedback: str = ""

    @model_validator(mode="after")
    def _v(self):
        if (self.text is None) == (self.regex is None):
            raise ValueError("mỗi đáp án cần đúng một trong hai trường: text hoặc regex")
        if self.text is not None and not self.text.strip():
            raise ValueError("đáp án text rỗng")
        if self.regex is not None:
            try:
                re.compile(self.regex)
            except re.error as e:
                raise ValueError(f"regex không hợp lệ: {e}") from None
        return self


class Short(_Q):
    type: Literal["short"]
    answers: list[TextAnswer] = Field(min_length=1)
    case_sensitive: bool = False
    ignore_spaces: bool = False
    ignore_accents: bool = False

    @model_validator(mode="after")
    def _v(self):
        if not any(a.fraction == 1 for a in self.answers):
            raise ValueError("cần ít nhất một đáp án có fraction = 1")
        return self


class Pair(_M):
    left: str = Field(min_length=1)
    right: str = Field(min_length=1)


class Matching(_Q):
    type: Literal["matching"]
    pairs: list[Pair] = Field(min_length=2)
    distractors: list[str] = []
    scoring: Literal["partial", "all_or_nothing"] = "partial"

    @model_validator(mode="after")
    def _v(self):
        lefts = [p.left.strip() for p in self.pairs]
        if len(set(lefts)) != len(lefts):
            raise ValueError("vế trái của các cặp bị trùng")
        rights = {p.right.strip() for p in self.pairs}
        if any(d.strip() in rights for d in self.distractors):
            raise ValueError("phương án nhiễu trùng với một vế phải đúng")
        return self

    def choices(self) -> list[str]:
        """Các lựa chọn vế phải (không trùng, giữ thứ tự xuất hiện)."""
        out: list[str] = []
        for r in [p.right.strip() for p in self.pairs] + [d.strip() for d in self.distractors]:
            if r and r not in out:
                out.append(r)
        return out


Question = Annotated[Union[Single, Multiple, Numeric, Short, Matching], Field(discriminator="type")]


class Quiz(_M):
    title: str = Field(min_length=1)
    subject: str = ""
    source: str = ""
    tags: list[str] = []
    description: str = ""
    time_limit_min: int = Field(0, ge=0)      # 0 = không giới hạn
    shuffle_options: bool = True
    shuffle_questions: bool = False
    topics: dict[str, str] = {}               # tên dễ đọc cho tags của câu, vd {"c2-dft" = "DFT"}
    questions: list[Question] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _auto_ids(cls, data):
        """Câu thiếu `id` được đánh số c1, c2, … theo thứ tự (không đụng tới id đã có)."""
        if isinstance(data, dict) and isinstance(data.get("questions"), list):
            used = {q.get("id") for q in data["questions"] if isinstance(q, dict)}
            n = 0
            for q in data["questions"]:
                if isinstance(q, dict) and not q.get("id"):
                    n += 1
                    while f"c{n}" in used:
                        n += 1
                    q["id"] = f"c{n}"
                    used.add(q["id"])
        return data

    @model_validator(mode="after")
    def _v(self):
        ids = [q.id for q in self.questions]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"id câu hỏi bị trùng: {', '.join(dup)}")
        return self

    def question(self, qid: str):
        for q in self.questions:
            if q.id == qid:
                return q
        raise KeyError(qid)

    @property
    def total_points(self) -> float:
        return sum(q.points for q in self.questions)


def format_errors(err: ValidationError, raw: dict | None = None) -> list[str]:
    """Lỗi pydantic → các dòng dễ đọc: `câu c3 (#3) › options: …`."""
    qs = (raw or {}).get("questions") if isinstance(raw, dict) else None
    out = []
    for e in err.errors():
        loc = list(e.get("loc", ()))
        where = []
        if len(loc) >= 2 and loc[0] == "questions" and isinstance(loc[1], int):
            i = loc[1]
            qid = qs[i].get("id") if isinstance(qs, list) and i < len(qs) and isinstance(qs[i], dict) else None
            where.append(f"câu {qid} (#{i + 1})" if qid else f"câu #{i + 1}")
            loc = loc[2:]
            if loc and loc[0] in TYPES:  # nhánh discriminated union
                loc = loc[1:]
        if loc:
            where.append(".".join(str(x) for x in loc))
        msg = e.get("msg", "")
        msg = msg.removeprefix("Value error, ")
        if e.get("type") == "extra_forbidden":
            msg = "trường không được hỗ trợ (gõ sai tên?)"
        elif e.get("type") == "union_tag_invalid":
            msg = f"type phải là một trong: {', '.join(TYPES)}"
        elif e.get("type") == "union_tag_not_found":
            msg = "thiếu trường type"
        out.append(f"{' › '.join(where) or 'đề'}: {msg}")
    return out


def parse_quiz(raw: dict) -> Quiz:
    return Quiz.model_validate(raw)
