"""Hỏi bằng chat web: chép đủ đề + code + test sai, không lộ đường dẫn; nút toolbar (sửa file) cần Claude Code."""
from types import SimpleNamespace as NS

from cp_judge.ui.chat import build_web_context


def test_web_context(tmp_path):
    (tmp_path / "statement.md").write_text("Cho $n$ số, tính tổng.", encoding="utf-8")
    sol = tmp_path / "main.cpp"
    sol.write_text("int main(){}", encoding="utf-8")
    p = NS(title="Tổng", url="https://example.com/p", time_limit_ms=1000, memory_mb=256, dir=tmp_path,
           solution_path=lambda: sol)
    rep = NS(verdict="WA", compile_log="", tests=[NS(name="01", verdict="AC", time_ms=1, message=""),
                                                  NS(name="02", verdict="WA", time_ms=2, message="khác dòng 1")])
    ctx = build_web_context(p, rep, True)
    for x in ("Tổng", "Cho $n$ số", "```cpp\nint main(){}", "Kết quả chấm: WA", "02: WA (2ms) khác dòng 1"):
        assert x in ctx
    assert "01: AC" not in ctx and str(tmp_path) not in ctx
    assert "WA" not in build_web_context(p, rep, False)
    assert build_web_context(None, None, True) == ""


def test_empty_box_asks_about_last_verdict():
    from cp_judge.ui.chat import ChatPanel
    rep, prob, checked = NS(verdict="WA"), object(), [True]
    me = NS(get_problem=lambda: prob, get_report=lambda: rep, ctx_report=NS(isChecked=lambda: checked[0]))
    ask = lambda: ChatPanel.web_default_question(me)            # noqa: E731
    assert "bị WA" in ask()
    rep.verdict = "AC"
    assert "độ phức tạp" in ask()
    checked[0] = False
    assert "Gợi ý hướng" in ask()
    prob = None
    assert ask() == ""
