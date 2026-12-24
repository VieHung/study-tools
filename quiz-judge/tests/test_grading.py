import pytest
from pydantic import TypeAdapter, ValidationError

from quiz_judge.grading import grade, grade_all, key_text, parse_number, response_text
from quiz_judge.model import Question, Quiz, format_errors

QA = TypeAdapter(Question)


def Q(**kw):
    kw.setdefault("id", "q")
    kw.setdefault("text", "?")
    return QA.validate_python(kw)


def opts(*flags):
    return [{"text": f"o{i}", "correct": bool(f)} for i, f in enumerate(flags)]


# ---- số -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,val", [
    ("80", 80), (" -3.5 ", -3.5), ("0,5", 0.5), ("1.234,5", 1234.5), ("1,234.5", 1234.5),
    ("1,234,567", 1234567), ("1e-9", 1e-9), ("1.5x10^-3", 1.5e-3), ("2*10^(3)", 2000), ("10^6", 1e6),
    ("3/4", 0.75), ("−2", -2), (".5", 0.5), ("１２", 12),
])
def test_parse_number(raw, val):
    assert parse_number(raw) == pytest.approx(val)


@pytest.mark.parametrize("raw", ["", "abc", "1/0", "1..2", "inf", "nan", "1 2 a"])
def test_parse_number_invalid(raw):
    assert parse_number(raw) is None


def test_numeric_tolerances_and_units():
    q = Q(type="numeric", points=2, unit="Mbps", answers=[{"value": 199.345, "tol": 0.01},
                                                         {"value": 199, "tol": 1, "fraction": 0.5}])
    assert grade(q, "199.345").status == "correct"
    assert grade(q, "199,34").status == "correct"
    assert grade(q, "199.34 Mbps").score == 2
    assert grade(q, "199.34 [Mbps]").score == 2
    g = grade(q, "198.5")
    assert g.status == "partial" and g.score == 1
    assert grade(q, "150").status == "wrong"
    assert grade(q, "199 kbps").status == "invalid"
    assert grade(q, "  ").status == "blank"


def test_numeric_relative_and_exact():
    q = Q(type="numeric", answers=[{"value": 130e6, "tol_rel": 0.02}])
    assert grade(q, "1.29e8").status == "correct"
    assert grade(q, "1.2e8").status == "wrong"
    exact = Q(type="numeric", answers=[{"value": 80}])
    assert grade(exact, "80").status == "correct"
    assert grade(exact, "80.001").status == "wrong"


def test_numeric_require_unit():
    q = Q(type="numeric", unit="mA", require_unit=True, answers=[{"value": 0.5}])
    assert grade(q, "0.5").status == "invalid"
    assert grade(q, "0.5 mA").status == "correct"
    assert grade(q, "0,5mA").status == "correct"


# ---- chuỗi -----------------------------------------------------------------------------------------
def test_short_normalization():
    q = Q(type="short", answers=[{"text": "DROP TABLE"}])
    assert grade(q, "  drop   table ").status == "correct"
    assert grade(q, "DROP TABLES").status == "wrong"
    spaces = Q(type="short", ignore_spaces=True, answers=[{"text": "(40,20)"}])
    assert grade(spaces, "( 40, 20 )").status == "correct"
    strict = Q(type="short", answers=[{"text": "(40,20)"}])
    assert grade(strict, "(40, 20)").status == "wrong"
    accents = Q(type="short", ignore_accents=True, answers=[{"text": "Lượng tử hóa"}])
    assert grade(accents, "luong tu hoa").status == "correct"
    assert grade(Q(type="short", answers=[{"text": "Lượng tử hóa"}]), "luong tu hoa").status == "wrong"
    # NFC vs NFD
    assert grade(Q(type="short", answers=[{"text": "hóa"}]), "hóa").status == "correct"


def test_short_case_sensitive_regex_and_fraction():
    q = Q(type="short", case_sensitive=True, answers=[
        {"text": "6c73d5"}, {"regex": r"0x6c73d5", "fraction": 0.5, "feedback": "bỏ 0x"}])
    assert grade(q, "6c73d5").status == "correct"
    assert grade(q, "6C73D5").status == "wrong"
    g = grade(q, "0x6c73d5")
    assert g.status == "partial" and g.message == "bỏ 0x"
    ci = Q(type="short", answers=[{"regex": r"\(\s*40\s*,\s*20\s*\)"}])
    assert grade(ci, "( 40 ,20)").status == "correct"


# ---- trắc nghiệm ----------------------------------------------------------------------------------------
def test_single():
    q = Q(type="single", options=opts(0, 1, 0))
    assert grade(q, 1).status == "correct"
    assert grade(q, "1").status == "correct"
    assert grade(q, 0).status == "wrong"
    assert grade(q, None).status == "blank"
    assert grade(q, 7).status == "invalid"


@pytest.mark.parametrize("scoring,chosen,expect", [
    ("all_or_nothing", [0, 2], 1), ("all_or_nothing", [0], 0), ("all_or_nothing", [0, 1, 2], 0),
    ("partial", [0], 0.5), ("partial", [0, 2], 1), ("partial", [0, 1], 0.0), ("partial", [0, 1, 2, 3], 0),
    ("partial", [0, 2, 1], 0.5),
    ("right_minus_wrong", [0, 2, 1], 0.5), ("right_minus_wrong", [1, 3], 0),
])
def test_multiple_scoring(scoring, chosen, expect):
    q = Q(type="multiple", scoring=scoring, options=opts(1, 0, 1, 0))
    assert grade(q, chosen).score == pytest.approx(expect)


def test_matching():
    q = Q(type="matching", points=4, pairs=[{"left": "+", "right": "public"}, {"left": "-", "right": "private"},
                                             {"left": "#", "right": "protected"}, {"left": "~", "right": "package"}],
          distractors=["static"])
    assert q.choices() == ["public", "private", "protected", "package", "static"]
    full = {"0": "public", "1": "private", "2": "protected", "3": "package"}
    assert grade(q, full).score == 4
    g = grade(q, {**full, "3": "static"})
    assert g.status == "partial" and g.score == 3 and g.detail["pairs_ok"] == [True, True, True, False]
    assert grade(q, {}).status == "blank"
    aon = Q(type="matching", scoring="all_or_nothing", pairs=[{"left": "a", "right": "1"}, {"left": "b", "right": "2"}])
    assert grade(aon, {"0": "1", "1": "1"}).score == 0


def test_matching_allows_repeated_rights():
    q = Q(type="matching", pairs=[{"left": "Khách hàng", "right": "công khai"},
                                  {"left": "Người tạo", "right": "công khai"}, {"left": "Mã", "right": "riêng tư"}])
    assert q.choices() == ["công khai", "riêng tư"]
    assert grade(q, {"0": "công khai", "1": "công khai", "2": "riêng tư"}).status == "correct"


# ---- validate ------------------------------------------------------------------------------------------------
def test_validation_messages():
    raw = {"title": "T", "questions": [
        {"id": "a", "type": "single", "text": "x", "options": opts(1, 1)},
        {"type": "multiple", "text": "y", "options": opts(0, 0)},
        {"type": "numeric", "text": "z", "answers": [{"value": 1, "fraction": 0.5}]},
        {"type": "short", "text": "w", "answers": [{"text": "a", "regex": "b"}]},
        {"type": "essay", "text": "v"},
        {"type": "single", "text": "u", "options": opts(1, 0), "answer": 1},
    ]}
    with pytest.raises(ValidationError) as e:
        Quiz.model_validate(raw)
    msgs = "\n".join(format_errors(e.value, raw))
    assert "câu a (#1)" in msgs and "đúng 1 phương án" in msgs
    assert "câu c1 (#2)" in msgs and "ít nhất 1 phương án" in msgs
    assert "fraction = 1" in msgs
    assert "text hoặc regex" in msgs
    assert "type phải là một trong" in msgs
    assert "gõ sai tên" in msgs


def test_auto_ids_and_duplicates():
    qz = Quiz.model_validate({"title": "T", "questions": [
        {"type": "single", "text": "x", "options": opts(1, 0)},
        {"id": "c1", "type": "single", "text": "y", "options": opts(1, 0)}]})
    assert [q.id for q in qz.questions] == ["c2", "c1"]
    with pytest.raises(ValidationError, match="trùng"):
        Quiz.model_validate({"title": "T", "questions": [
            {"id": "a", "type": "single", "text": "x", "options": opts(1, 0)},
            {"id": "a", "type": "single", "text": "y", "options": opts(1, 0)}]})


def test_grade_all_and_texts():
    qz = Quiz.model_validate({"title": "T", "questions": [
        {"id": "a", "type": "single", "text": "x", "options": opts(0, 1)},
        {"id": "b", "type": "numeric", "points": 3, "text": "y", "unit": "s", "answers": [{"value": 80, "tol": 0.5}]},
    ]})
    r = grade_all(qz, {"a": 1, "b": "70"})
    assert r["score"] == 1 and r["max"] == 4 and r["percent"] == 25.0
    assert r["items"]["b"]["status"] == "wrong"
    assert key_text(qz.question("b")) == "80 s (±0.5)"
    assert key_text(qz.question("a")) == "B. o1"
    assert response_text(qz.question("a"), 1) == "B. o1"
    assert response_text(qz.question("a"), None) == "(bỏ trống)"
    assert set(grade_all(qz, {}, ["b"])["items"]) == {"b"}


def test_key_text_hides_trap_answers():
    q = Q(type="numeric", answers=[{"value": 199.345, "tol": 0.01}, {"value": 99.08, "tol": 0.01, "fraction": 0,
                                                                     "feedback": "chưa đổi dB"}])
    assert key_text(q) == "199.345 (±0.01)"
    g = grade(q, "99.08")
    assert g.status == "wrong" and g.message == "chưa đổi dB"
    s = Q(type="short", answers=[{"text": "a"}, {"text": "b", "fraction": 0}])
    assert key_text(s) == "a"
