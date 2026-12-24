"""Ghi chú (notes.md + theo câu) và ôn tập ngắt quãng (Leitner)."""
import json
from datetime import date, timedelta

import pytest

from quiz_judge import library, session
from quiz_judge.cli import main

QUIZ = '''title = "T"

[[questions]]
id = "a"
type = "single"
text = "Câu **A**?"
options = [{text = "x", correct = true}, {text = "y"}]

[[questions]]
id = "b"
type = "numeric"
text = "Câu B?"
answers = [{value = 2}]

[[questions]]
id = "c"
type = "short"
text = "Câu C?"
answers = [{text = "ok"}]
'''

D0 = date(2026, 12, 1)


@pytest.fixture
def e(tmp_lib, tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "quiz.toml").write_text(QUIZ, encoding="utf-8")
    library.create("t", library.read_source(d)[0])
    return library.get("t")


def _done(e, resp, day):
    a = library.new_attempt(e, "practice", seed=1)
    library.finish_attempt(e, a, resp)
    return library.update_srs(e, a, today=day)


def test_leitner_boxes_and_due(e):
    assert e.due(D0) == [] and e.srs() == {}
    assert _done(e, {"a": 0, "b": "1"}, D0) == {"a": 3, "b": 1, "c": 1}   # đúng lần đầu → hộp 3
    s = e.srs()
    assert s["a"]["due"] == (D0 + timedelta(days=4)).isoformat() and s["b"]["due"] == (D0 + timedelta(days=1)).isoformat()
    assert e.due(D0) == []
    assert e.due(D0 + timedelta(days=1)) == ["b", "c"]
    assert e.due(D0 + timedelta(days=4)) == ["a", "b", "c"]
    # ôn: b đúng → hộp 2, c vẫn sai → hộp 1, a đúng → hộp 4
    assert _done(e, {"a": 0, "b": "2", "c": "no"}, D0 + timedelta(days=4)) == {"a": 4, "b": 2, "c": 1}
    for _ in range(5):
        _done(e, {"a": 0}, D0)
    assert e.srs()["a"]["box"] == 5 and e.srs()["a"]["streak"] == 7
    _done(e, {"a": 1}, D0)
    assert e.srs()["a"]["box"] == 1 and e.srs()["a"]["streak"] == 0


def test_pin_and_unpin(e):
    e.pin("c", True, today=D0)
    assert e.due(D0) == ["c"] and e.pinned() == ["c"] and "pinned" not in e.srs()["c"]
    e.pin("c", False)
    assert "c" not in e.srs() and e.pinned() == []   # chỉ ghim, chưa làm → bỏ khỏi lịch
    _done(e, {"a": 0}, D0)
    e.pin("a", True, today=D0)
    e.pin("a", False)
    assert e.srs()["a"]["box"] == 1 and e.pinned() == []   # đã có lịch → giữ


def test_pins_survive_grading(e):
    """Lỗi cũ: chấm bài ghi đè bản ghi srs.json của câu → mất ghim. Ghim giờ ở pins.json riêng."""
    e.pin("a", True, today=D0)
    e.pin("c", True, today=D0)
    at = e.pins()["a"]["at"]
    _done(e, {"a": 0, "b": "2", "c": "sai"}, D0)
    _done(e, {"a": 0}, D0 + timedelta(days=1))
    assert e.pinned() == ["a", "c"] and e.pins()["a"]["at"] == at
    assert library.get("t").pinned() == ["a", "c"]              # đọc lại từ đĩa
    assert (e.dir / ".qj" / "pins.json").is_file()


def test_legacy_srs_pinned_migrates(e):
    (e.dir / ".qj").mkdir(exist_ok=True)
    (e.dir / ".qj" / "srs.json").write_text(json.dumps(
        {"b": {"box": 1, "due": "2026-12-01", "pinned": True}, "a": {"box": 2, "due": "2026-12-05", "last": "x"}}))
    assert e.pinned() == ["b"]
    assert "pinned" not in e.srs()["b"] and e.srs()["b"]["box"] == 1   # lịch ôn giữ nguyên, cờ cũ bỏ
    _done(e, {"b": "2"}, D0)
    assert e.pinned() == ["b"]


def test_pinned_page_and_mode(e, capsys):
    with pytest.raises(ValueError, match="Chưa ghim"):
        session.start(e, "pinned")
    assert session.pinned_view(e)["items"] == [] and session.overview(e)["pinned"] == 0
    e.pin("c")
    e.pin("a")
    e.set_qnote("c", "nhớ ok")
    pv = session.pinned_view(e)
    assert [(it["id"], it["n"]) for it in pv["items"]] == [("a", 1), ("c", 3)]
    a_it, c_it = pv["items"]
    assert a_it["pinned"] and a_it["pinned_at"] and a_it["seen"] == 0 and c_it["note"] == "nhớ ok"
    assert [o["correct"] for o in a_it["options"]] == [True, False] and c_it["key_text"]
    assert session.overview(e)["pinned"] == 2
    att = session.start(e, "pinned")
    assert att["mode"] == "pinned" and att["qids"] == ["a", "c"]
    att = session.submit(e, att, {"a": 0, "c": "ok"})
    rv = session.review(e, att)
    assert all(it["pinned"] for it in rv["items"]) and e.pinned() == ["a", "c"]
    assert session.pinned_view(e)["items"][0]["seen"] == 1
    # CLI
    assert main(["pin", "t", "b", "--undo"]) == 0 and e.pinned() == ["a", "c"]
    assert main(["pin", "t", "a", "--undo"]) == 0 and e.pinned() == ["c"]
    assert main(["pin", "t", "zz"]) == 2
    capsys.readouterr()
    assert main(["--json", "pins", "t"]) == 0
    assert [r["id"] for r in json.loads(capsys.readouterr().out)["pinned"]] == ["c"]


def test_srs_mode_start(e):
    with pytest.raises(ValueError, match="không có câu"):
        session.start(e, "srs")
    e.pin("b", True)
    a = session.start(e, "srs")
    assert a["mode"] == "srs" and a["qids"] == ["b"]
    a = session.submit(e, a, {"b": "2"})
    assert a["srs_after"] == {"b": 2} and e.due() == []
    rv = session.review(e, a)
    assert rv["items"][0]["srs"]["box"] == 2 and rv["srs_after"] == {"b": 2}


def test_notes_roundtrip_and_export(e, capsys):
    assert e.notes() == ""
    e.save_notes("")                          # rỗng, chưa có file → không tạo file
    assert not e.notes_file.exists()
    e.save_notes("## Công thức\n$x^2$")
    assert e.notes_file.read_text(encoding="utf-8") == "## Công thức\n$x^2$"
    e.set_qnote("b", "nhớ đổi đơn vị")
    e.set_qnote("a", "  ")
    assert set(e.qnotes()) == {"b"}
    items = session.note_list(e)
    assert [(i["id"], i["n"], i["note"]) for i in items] == [("b", 2, "nhớ đổi đơn vị")]
    md = session.export_markdown(e)
    assert "## Ghi chú" in md and "$x^2$" in md and "### Câu 2 (b)" in md and "**Đáp án:** 2" in md
    ov = session.overview(e)
    assert ov["noted"] == 1 and ov["unseen"] == 3 and ov["due"] == 0
    item = session.review_item(e, e.quiz.question("b"), "2", {"status": "correct", "score": 1, "max": 1}, 2)
    assert item["note"] == "nhớ đổi đơn vị"
    assert main(["--json", "notes", "t"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["notes"].startswith("## Công thức") and out["questions"][0]["id"] == "b"
    e.set_qnote("b", "")
    assert e.qnotes() == {}


def test_state_files_written_under_qj(e):
    e.set_qnote("a", "x")
    e.pin("a")
    assert (e.dir / ".qj" / "notes.json").is_file() and (e.dir / ".qj" / "srs.json").is_file()
    assert (e.dir / ".qj" / "pins.json").is_file()


def test_topics_and_tag_mode(tmp_lib, tmp_path):
    d = tmp_path / "t2"
    d.mkdir()
    (d / "quiz.toml").write_text(QUIZ.replace('id = "a"', 'id = "a"\ntags = ["c1-lay-mau"]')
                                 .replace('id = "b"', 'id = "b"\ntags = ["c1-lay-mau", "c2-dft"]\norigin = "x#c9"'),
                                 encoding="utf-8")
    library.create("t2", library.read_source(d)[0])
    e = library.get("t2")
    before = library.key_hash(e.quiz.question("b"))
    a = session.start(e, "tag:c2-dft")
    assert a["qids"] == ["b"] and a["mode"] == "practice"
    session.submit(e, a, {"b": "2"})
    a = session.start(e, "tag:c1-lay-mau")
    session.submit(e, a, {"a": 1, "b": "2"})
    tp = {t["tag"]: t for t in session.topics(e)}
    assert tp["c2-dft"] == {"tag": "c2-dft", "name": "", "n": 1, "seen": 2, "correct": 2, "rate": 100}
    assert tp["c1-lay-mau"]["seen"] == 3 and tp["c1-lay-mau"]["rate"] == 67
    with pytest.raises(ValueError):
        session.start(e, "tag:khong-co")
    # đổi tag không làm mất xác nhận đáp án
    e.path.write_text(e.path.read_text(encoding="utf-8").replace('"c2-dft"', '"c2-fft"'), encoding="utf-8")
    assert library.key_hash(library.get("t2").quiz.question("b")) == before
