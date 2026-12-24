import pytest

from quiz_judge.calc import CalcError, calc
from quiz_judge.gift import parse_gift
from quiz_judge.grading import grade
from quiz_judge.model import Quiz

GIFT = r"""
// comment
$CATEGORY: mmt

::RTT:: Thông số RTT cho biết điều gì? {
=Trễ 2 chiều giữa nút nguồn và nút đích#Đúng rồi
~Trễ lan truyền
~Trễ hàng đợi
####RTT = round trip time
}

Khi tắc nghẽn: {
~%50%Thông lượng giảm
~%50%Độ trễ tăng
~%-100%Băng thông giảm
}

TCP là giao thức hướng kết nối. {T}

Lệnh SQL xoá bảng là gì? {=DROP TABLE =drop table#ok}

Thời gian truyền file 10 MB qua link 1 Mbps (giây)? {#80:0.5}

Dung lượng kênh (Mbps)? {#
=199.345:0.01
=%50%199:1
}

Ghép giao thức với tầng. {
=HTTP -> Ứng dụng
=TCP -> Giao vận
=IP -> Mạng
= -> Phiên
}

Giá trị 2 \= 1 + 1 có \{đúng\} không? {TRUE}

Mô tả đoạn văn không có đáp án.

Viết một đoạn tự luận. {}

Thủ đô của Việt Nam là {=Hà Nội ~Huế ~Đà Nẵng} từ năm 1010.
"""


def test_gift_all_types():
    raw, warns = parse_gift(GIFT, title="t")
    qz = Quiz.model_validate(raw)
    types = [q.type for q in qz.questions]
    assert types == ["single", "multiple", "single", "short", "numeric", "numeric", "matching", "single", "single"]
    rtt, cong, tf, sql, num, num2, match, esc, cloze = qz.questions
    assert rtt.options[0].correct and rtt.options[0].feedback == "Đúng rồi"
    assert rtt.explanation == "RTT = round trip time"
    assert cong.scoring == "partial" and [o.correct for o in cong.options] == [True, True, False]
    assert grade(cong, [0, 1]).status == "correct"
    assert tf.options[0].text == "Đúng" and tf.options[0].correct
    assert grade(sql, "drop TABLE").status == "correct"
    assert grade(num, "80.3").status == "correct" and grade(num, "81").status == "wrong"
    assert grade(num2, "199.5").score == 0.5
    assert match.choices() == ["Ứng dụng", "Giao vận", "Mạng", "Phiên"]
    assert "2 = 1 + 1" in esc.text and "{đúng}" in esc.text
    assert "_____" in cloze.text and "1010" in cloze.text
    assert all(q.key_by == "doc" for q in qz.questions)
    assert len(warns) == 2 and any("tự luận" in w for w in warns) and any("mô tả" in w for w in warns)


def test_gift_range_numeric():
    raw, _ = parse_gift("Số? {#1..5}")
    q = Quiz.model_validate(raw).questions[0]
    assert grade(q, "4.9").status == "correct" and grade(q, "5.2").status == "wrong"


@pytest.mark.parametrize("expr,val", [
    ("20e6*log2(1+10^(30/10))/1e6", 199.3445), ("inv(30, 113)", 49), ("powmod(5, 117, 19)", pow(5, 117, 19)),
    ("10*8/1", 80), ("undb(35)", 3162.2777), ("db(1000)", 30), ("comb(5,2)", 10), ("2**100", 2**100),
    ("sqrt(2)", 2 ** 0.5), ("gcd(12, 18)", 6), ("-3 % 7", 4),
])
def test_calc(expr, val):
    assert calc(expr) == pytest.approx(val, rel=1e-6)


@pytest.mark.parametrize("expr", ["__import__('os')", "open('x')", "a.b", "1/0", "2^100000", "[1,2]", "x",
                                  "factorial(100000)", "lambda: 1", "inv(2, 4)"])
def test_calc_rejects(expr):
    with pytest.raises(CalcError):
        calc(expr)
