"""Hồi quy cho các lỗi tìm được khi review: cổng xác nhận, qj pdf, calc DoS, ánh xạ câu trả lời khi đề đổi,
trọng số GIFT, regex + ignore_*, ghép cặp có khoảng trắng."""
import json
import shutil
import subprocess
import sys

import pytest
from pydantic import TypeAdapter

from quiz_judge import library, llm
from quiz_judge.calc import CalcError, calc, fmt
from quiz_judge.cli import main
from quiz_judge.gift import parse_gift
from quiz_judge.grading import grade
from quiz_judge.model import Question, Quiz

QA = TypeAdapter(Question)
QUIZ = '''title = "T"

[[questions]]
id = "a"
type = "single"
text = "?"
options = [{text = "x", correct = true}, {text = "y"}, {text = "z"}]

[[questions]]
id = "m"
type = "multiple"
text = "?"
options = [{text = "p", correct = true}, {text = "q"}, {text = "r", correct = true}]

[[questions]]
id = "g"
type = "matching"
text = "?"
pairs = [{left = "L1", right = "R1"}, {left = "L2", right = "R2"}]
'''


def test_confirm_refused_inside_claude(tmp_lib, tmp_path, monkeypatch, capsys):
    d = tmp_path / "d"
    d.mkdir()
    (d / "quiz.toml").write_text(QUIZ, encoding="utf-8")
    assert main(["new", "t", "--from", str(d)]) == 0
    for var in ("QJ_CLAUDE", "CLAUDECODE"):
        monkeypatch.setenv(var, "1")
        assert main(["--json", "confirm", "t", "--all"]) == 2
        assert main(["confirm", "--json", "t", "a"]) == 2
        monkeypatch.delenv(var)
    assert library.get("t").key_summary()["user"] == 0
    assert main(["confirm", "t", "a"]) == 0
    assert library.get("t").key_summary()["user"] == 1
    capsys.readouterr()


def test_permissions_deny_json_confirm_and_sources():
    args = llm.build_args(None, add_dirs=["/home/u/exams"])
    allowed = args[args.index("--allowedTools") + 1]
    denied = args[args.index("--disallowedTools") + 1]
    assert "pdftotext" not in allowed and "pdftoppm" not in allowed
    assert "Bash(qj --json confirm:*)" in denied
    assert "Write(//home/u/exams/**)" in denied and "Edit(//home/u/exams/**)" in denied


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="cần poppler-utils")
def test_qj_pdf_render_only_inside_library(tmp_lib, tmp_path, capsys):
    pdf = tmp_path / "a.pdf"
    # PDF tối thiểu 1 trang
    subprocess.run([sys.executable, "-c", "import sys;sys.stdout.write('%PDF-1.1\\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj "
                    "2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>"
                    "endobj\\ntrailer<</Root 1 0 R>>\\n%%EOF')"], stdout=pdf.open("w"), check=True)
    (tmp_lib / "t" / ".qj").mkdir(parents=True)
    bad = [str(tmp_path / "x.png"), str(tmp_lib / "t" / ".qj" / "state.png"), str(tmp_lib / "t" / "a.json"),
           str(tmp_lib / ".." / "esc.png")]
    for out in bad:
        assert main(["pdf", "render", str(pdf), "--page", "1", "--out", out]) == 2, out
    good = tmp_lib / ".drafts" / "t" / "images" / "c1.png"
    assert main(["pdf", "render", str(pdf), "--page", "1", "--dpi", "30", "--out", str(good)]) == 0
    assert good.is_file()
    assert main(["pdf", "render", str(pdf), "--page", "1", "--crop", "1,2,x", "--out", str(good)]) == 2
    capsys.readouterr()


@pytest.mark.parametrize("expr", ["pow(10, 10**7)", "(10**10000)**10000", "1<<10**6", "2.0**5000", "(2**5000)*(2**5000)"
                                  "*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)"
                                  "*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)*(2**5000)"
                                  "*(2**5000)*(2**5000)"])
def test_calc_dos_rejected(expr):
    with pytest.raises(CalcError):
        calc(expr)


def test_calc_big_int_prints(capsys):
    assert len(fmt(calc("10**5000"))) == 5001
    assert main(["--json", "calc", "10**5000"]) == 0
    assert len(json.loads(capsys.readouterr().out)["value"]) == 5001


def test_options_reordered_after_attempt(tmp_lib, tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "quiz.toml").write_text(QUIZ, encoding="utf-8")
    library.create("t", library.read_source(d)[0])
    e = library.get("t")
    a = library.new_attempt(e, "exam", seed=3)
    library.finish_attempt(e, a, {"a": 0, "m": [0, 2], "g": {"0": "R1", "1": "R2"}})
    e.save_attempt(a)
    assert a["result"]["score"] == 3
    # đảo thứ tự phương án / cặp, thêm phương án mới ở đầu
    e.path.write_text(QUIZ.replace('{text = "x", correct = true}, {text = "y"}', '{text = "new"}, {text = "y"}, '
                                   '{text = "x", correct = true}')
                      .replace('{text = "p", correct = true}, {text = "q"}, {text = "r", correct = true}',
                               '{text = "r", correct = true}, {text = "q"}, {text = "p", correct = true}')
                      .replace('{left = "L1", right = "R1"}, {left = "L2", right = "R2"}',
                               '{left = "L2", right = "R2"}, {left = "L1", right = "R1"}'), encoding="utf-8")
    e = library.get("t")
    assert library.regrade(e) == 1
    assert e.attempts()[0]["result"]["score"] == 3
    from quiz_judge import session
    rv = session.review(e, e.attempts()[0])
    a_item = next(i for i in rv["items"] if i["id"] == "a")
    assert [o["text"] for o in a_item["options"] if o["chosen"]] == ["x"]
    # đáp án thật sự đổi → chấm lại phản ánh đúng
    e.path.write_text(e.path.read_text(encoding="utf-8").replace('{text = "x", correct = true}', '{text = "x"}')
                      .replace('{text = "new"}', '{text = "new", correct = true}'), encoding="utf-8")
    e = library.get("t")
    library.regrade(e)
    assert e.attempts()[0]["result"]["items"]["a"]["status"] == "wrong"


def test_gift_weights_kept():
    raw, _ = parse_gift("Q1 {=A ~%50%B ~C}\n\nQ2 {~%100%A ~%50%B ~C}\n\nQ3 {~%50%A ~%50%B ~%-100%C}")
    q1, q2, q3 = Quiz.model_validate(raw).questions
    for q in (q1, q2):
        assert q.type == "single"
        assert grade(q, 0).score == 1 and grade(q, 1).score == 0.5 and grade(q, 2).score == 0
    assert q3.type == "multiple" and q3.scoring == "partial" and grade(q3, [0, 1]).score == 1


def test_single_fraction_validation():
    with pytest.raises(Exception, match="trọn điểm"):
        QA.validate_python({"id": "q", "type": "single", "text": "?",
                            "options": [{"text": "a", "correct": True, "fraction": 0.5}, {"text": "b"}]})
    with pytest.raises(Exception, match="chỉ dùng cho câu single"):
        QA.validate_python({"id": "q", "type": "multiple", "text": "?",
                            "options": [{"text": "a", "correct": True}, {"text": "b", "fraction": 0.5}]})


def test_regex_with_ignore_flags():
    q = QA.validate_python({"id": "q", "type": "short", "text": "?", "ignore_accents": True, "ignore_spaces": True,
                            "answers": [{"regex": "Hà Nội"}]})
    assert grade(q, "Hà Nội").status == "correct"
    assert grade(q, "hà   nội").status == "correct"
    assert grade(q, "Ha Noi").status == "correct"


def test_matching_right_with_spaces():
    q = QA.validate_python({"id": "q", "type": "matching", "text": "?",
                            "pairs": [{"left": "a", "right": "x  y"}, {"left": "b", "right": "z"}]})
    assert grade(q, {"0": "x  y", "1": "z"}).status == "correct"
