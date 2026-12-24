"""Các lỗi từ review cuối: mỗi test tái hiện một lỗi."""
import shutil
import sys
from pathlib import Path

from cp_judge import cli, judge, llm, problem, runner, verify

FIX = Path(__file__).parent / "fixtures"
AC = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){long long a,b;cin>>a>>b;cout<<a+b;}"


def test_stale_verify_does_not_revert_status_or_solution(tmp_lib, tmp_path):
    shutil.copytree(FIX / "maxsub", tmp_lib / "maxsub")
    stale = problem.load(tmp_lib / "maxsub")          # cpj verify nạp bài lúc bắt đầu…
    fresh = problem.load(tmp_lib / "maxsub")
    shutil.copy(tmp_lib / "maxsub" / "gen" / "sol.cpp", tmp_lib / "maxsub" / "main.cpp")
    assert judge.judge(fresh).verdict == "AC"          # …trong lúc đó người dùng AC
    other = tmp_path / "Đổi tiền.cpp"
    other.write_text("// x")
    problem.update(tmp_lib / "maxsub", solution=str(other))  # và đổi file lời giải
    verify._set_verified(stale, "sol=brute", 200)      # verify xong, ghi kết quả
    p = problem.load(tmp_lib / "maxsub")
    assert p.status == "ac" and p.solution == str(other) and p.verified["level"] == "sol=brute"


def test_judge_does_not_revert_verified(tmp_lib):
    shutil.copytree(FIX / "maxsub", tmp_lib / "maxsub")
    stale = problem.load(tmp_lib / "maxsub")
    verify._set_verified(problem.load(tmp_lib / "maxsub"), "sol=brute", 200)
    shutil.copy(tmp_lib / "maxsub" / "gen" / "sol.cpp", tmp_lib / "maxsub" / "main.cpp")
    judge.judge(stale)
    assert problem.load(tmp_lib / "maxsub").verified["level"] == "sol=brute"


def test_corrupt_problem_toml_is_skipped(tmp_lib, capsys):
    problem.create(tmp_lib, "ok", "OK", "pasted")
    bad = tmp_lib / "bad"
    bad.mkdir()
    (bad / "problem.toml").write_text('title = "x\n')
    assert [p.slug for p in problem.list_problems()] == ["ok"]
    assert problem.last_errors and "bad" in problem.last_errors[0]
    assert cli.main(["list"]) == 0
    assert "bad" in capsys.readouterr().err


def test_claude_cannot_write_generated_out_or_mark_ac():
    a = llm.build_args(None)
    allowed = a[a.index("--allowedTools") + 1]
    denied = a[a.index("--disallowedTools") + 1]
    assert "python3" not in allowed and "g++" not in allowed
    assert "Bash(cpj mark-ac:*)" in denied
    assert "Write(**/tests/[0-9]*.out)" in denied and "Edit(**/tests/[0-9]*.out)" in denied


def test_add_dirs_only_slides():
    for d in llm.default_add_dirs():
        assert d.endswith("slides")


def test_cli_mark_ac_needs_confirmation(tmp_lib, monkeypatch, capsys):
    shutil.copytree(FIX / "maxsub", tmp_lib / "maxsub")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    code = cli.main(["mark-ac", "maxsub", str(tmp_lib / "maxsub" / "gen" / "sol.cpp")])
    assert code == 2 and "--yes" in capsys.readouterr().err
    assert problem.get("maxsub").verified["level"] == "none"
    assert cli.main(["mark-ac", "maxsub", str(tmp_lib / "maxsub" / "gen" / "sol.cpp"), "--yes"]) == 0


def test_cli_samples_from_brute(tmp_lib, capsys):
    shutil.copytree(FIX / "maxsub", tmp_lib / "maxsub")
    d = tmp_lib / "maxsub" / "tests"
    (d / "sample-02.in").write_text("2\n-3 -1\n")
    assert cli.main(["samples", "maxsub", "--json"]) == 0
    assert (d / "sample-02.out").read_text().strip() == "-1"
    assert (d / "sample-01.out").read_text().strip() == "5"  # có sẵn thì giữ nguyên


def test_static_array_over_limit_is_mle(tmp_lib):
    shutil.copytree(FIX / "aplusb", tmp_lib / "aplusb")
    (tmp_lib / "aplusb" / "main.cpp").write_text(
        "#include <bits/stdc++.h>\nint a[400000000];\nint main(){long long x,y;std::cin>>x>>y;"
        "a[x]=1;std::cout<<x+y+a[5];}")
    r = judge.judge(problem.get("aplusb"))
    assert r.tests[0].verdict == "MLE", r.tests[0]
    assert runner.static_memory_mb(runner.compile_source(tmp_lib / "aplusb" / "main.cpp").argv[0]) > 1500
