import json

from quiz_judge import library
from quiz_judge.cli import main

QUIZ = '''
title = "Demo"
subject = "Mạng máy tính"

[[questions]]
id = "rtt"
type = "single"
key_by = "doc"
text = "RTT?"
options = [{text = "2 chiều", correct = true}, {text = "1 chiều"}]

[[questions]]
id = "thr"
type = "numeric"
points = 2
text = "Thời gian (s)?"
unit = "s"
answers = [{value = 80, tol = 0.5}]

[[questions]]
id = "osi"
type = "matching"
text = "Ghép"
pairs = [{left = "HTTP", right = "Ứng dụng"}, {left = "IP", right = "Mạng"}]
distractors = ["Phiên"]
'''


def run(capsys, *argv):
    code = main(["--json", *argv])
    out = capsys.readouterr().out
    return code, json.loads(out) if out.strip() else None


def make(tmp_path, text=QUIZ):
    d = tmp_path / "draft"
    d.mkdir(exist_ok=True)
    (d / "quiz.toml").write_text(text, encoding="utf-8")
    return d


def test_new_show_check_confirm(tmp_lib, tmp_path, capsys):
    d = make(tmp_path)
    (d / "images").mkdir()
    (d / "images" / "a.png").write_bytes(b"x")
    code, r = run(capsys, "new", "mmt-demo", "--from", str(d))
    assert code == 0 and r["questions"] == 3
    assert (tmp_lib / "mmt-demo" / "images" / "a.png").exists()
    code, r = run(capsys, "show", "mmt-demo", "--keys")
    assert r["keys"] == {"user": 0, "doc": 1, "claude": 2}
    assert [i["key"] for i in r["items"]][1] == "80 s (±0.5)"
    assert run(capsys, "check", "mmt-demo", "thr", "80.2 s")[0] == 0
    code, r = run(capsys, "check", "mmt-demo", "thr", "70")
    assert code == 1 and r["status"] == "wrong"
    assert run(capsys, "check", "mmt-demo", "rtt", "A")[0] == 0
    assert run(capsys, "check", "mmt-demo", "osi", "HTTP=Ứng dụng; 2=Mạng")[0] == 0
    assert run(capsys, "check", "mmt-demo", "rtt", "Z")[0] == 2
    assert run(capsys, "confirm", "mmt-demo", "thr")[0] == 0
    assert run(capsys, "show", "mmt-demo")[1]["keys"]["user"] == 1
    # sửa đáp án → mất xác nhận
    e = library.get("mmt-demo")
    e.path.write_text(QUIZ.replace("value = 80", "value = 81"), encoding="utf-8")
    assert run(capsys, "show", "mmt-demo")[1]["keys"]["user"] == 0
    assert run(capsys, "flag", "mmt-demo", "rtt", "--note", "nghi sai")[0] == 0
    assert run(capsys, "show", "mmt-demo")[1]["flags"] == {"rtt": "nghi sai"}


def test_validate_and_errors(tmp_lib, tmp_path, capsys):
    bad = make(tmp_path, QUIZ.replace('correct = true}, {text = "1 chiều"}', 'correct = true}, {text = "2 chiều"}'))
    code, r = run(capsys, "validate", str(bad))
    assert code == 1 and "trùng" in r["errors"][0]
    code, r = run(capsys, "new", "x", "--from", str(bad))
    assert code == 1 and not (tmp_lib / "x").exists()
    syntax = make(tmp_path, "title = ")
    assert run(capsys, "validate", str(syntax))[0] == 1
    assert run(capsys, "show", "khong-co")[0] == 2
    # đề lỗi trong thư viện vẫn được liệt kê
    (tmp_lib / "hong").mkdir()
    (tmp_lib / "hong" / "quiz.toml").write_text('title = "H"\nquestions = []\n')
    code, rows = run(capsys, "list")
    assert rows[0]["slug"] == "hong" and not rows[0]["valid"]


def test_import_gift_and_slug(tmp_lib, tmp_path, capsys):
    f = tmp_path / "Mạng máy tính quiz.gift"
    f.write_text("RTT? {=2 chiều ~1 chiều}\n\nSố? {#3}", encoding="utf-8")
    code, r = run(capsys, "import", str(f), "--subject", "MMT")
    assert code == 0 and r["slug"] == "mang-may-tinh-quiz" and r["questions"] == 2
    assert r["keys"]["doc"] == 2
    assert run(capsys, "import", str(f))[0] == 1          # đã có
    assert run(capsys, "import", str(f), "--force")[0] == 0


def test_attempt_flow_and_stats(tmp_lib, tmp_path, capsys):
    run(capsys, "new", "d", "--from", str(make(tmp_path)))
    e = library.get("d")
    a = library.new_attempt(e, "exam", seed=1)
    assert set(a["order"]) == {"rtt", "osi"} and sorted(a["order"]["osi"]) == ["Mạng", "Phiên", "Ứng dụng"]
    library.finish_attempt(e, a, {"rtt": 0, "thr": "79", "osi": {"0": "Ứng dụng", "1": "Phiên"}})
    e.save_attempt(a)
    assert a["result"]["score"] == 1.5 and a["result"]["max"] == 4
    st = library.stats(e)
    assert st["attempts"] == 1 and st["last_wrong"] == ["thr", "osi"]
    retry = library.new_attempt(e, "retry", qids=st["last_wrong"])
    assert retry["qids"] == ["thr", "osi"]
    # sửa đáp án rồi chấm lại
    e.path.write_text(QUIZ.replace("value = 80", "value = 79"), encoding="utf-8")
    code, r = run(capsys, "regrade", "d")
    assert r["regraded"] == 1
    assert library.get("d").attempts()[0]["result"]["score"] == 3.5


def test_calc_cli(capsys):
    assert main(["calc", "inv(30,113)"]) == 0
    assert capsys.readouterr().out.strip() == "49"
    assert main(["calc", "1/0"]) == 1


def test_format_examples_are_valid():
    import re
    import tomllib
    from quiz_judge.cli import FORMAT_FILE
    from quiz_judge.model import Quiz
    md = FORMAT_FILE.read_text(encoding="utf-8")
    blocks = [b for b in re.findall(r"```toml\n(.*?)```", md, re.S) if "[[questions]]" in b]
    assert len(blocks) == 5
    head = tomllib.loads(re.findall(r"```toml\n(.*?)```", md, re.S)[0])
    raw = {**head, "questions": [tomllib.loads(b)["questions"][0] for b in blocks]}
    qz = Quiz.model_validate(raw)
    assert [q.type for q in qz.questions] == ["single", "multiple", "numeric", "short", "matching"]


def test_shuffle_keeps_positional_options():
    import random
    from pydantic import TypeAdapter
    from quiz_judge.library import shuffle_options
    from quiz_judge.model import Question
    QA = TypeAdapter(Question)

    def q(*texts):
        return QA.validate_python({"id": "q", "type": "single", "text": "?",
                                   "options": [{"text": t, "correct": i == 0} for i, t in enumerate(texts)]})
    for seed in range(30):
        rng = random.Random(seed)
        o = shuffle_options(q("a", "b", "c", "Tất cả đáp án đều sai"), rng)
        assert o[3] == 3 and sorted(o) == [0, 1, 2, 3]
        o = shuffle_options(q("a", "Cả A và B đều đúng", "c", "d"), rng)
        assert o == [0, 1, 2, 3]
        assert shuffle_options(q("Sai", "Đúng"), rng) == [0, 1]
        o = shuffle_options(q("x", "y", "Không có đáp án nào đúng", "z", "All of the above"), rng)
        assert o[2] == 2 and o[4] == 4
    assert any(shuffle_options(q("a", "b", "c", "d"), random.Random(s)) != [0, 1, 2, 3] for s in range(5))
