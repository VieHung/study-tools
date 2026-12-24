import shutil
import threading
from pathlib import Path

import pytest

from cp_judge import judge, problem

FIX = Path(__file__).parent / "fixtures" / "aplusb"
HDR = "#include <bits/stdc++.h>\nusing namespace std;\n"
AC = HDR + "int main(){long long a,b;cin>>a>>b;cout<<a+b<<'\\n';}"


@pytest.fixture
def prob(tmp_lib):
    shutil.copytree(FIX, tmp_lib / "aplusb")
    return problem.load(tmp_lib / "aplusb")


def write_sol(p, code):
    (p.dir / "main.cpp").write_text(code)


def test_ac(prob):
    write_sol(prob, AC)
    seen = []
    r = judge.judge(prob, on_test=seen.append)
    assert r.verdict == "AC"
    assert [t.verdict for t in r.tests] == ["AC"] * 3
    assert [t.name for t in seen] == ["sample-01", "01", "02"]
    assert r.tests[0].sample is True
    assert problem.load(prob.dir).status == "ac"
    assert r.to_dict()["tests"][0]["verdict"] == "AC"


def test_wa_runs_all_tests(prob):
    write_sol(prob, HDR + "int main(){long long a,b;cin>>a>>b;cout<<a-b;}")
    r = judge.judge(prob)
    assert r.verdict == "WA"
    assert len(r.tests) == 3
    assert "mong đợi" in r.tests[0].message
    assert problem.load(prob.dir).status == "tried"


def test_ce(prob):
    write_sol(prob, "int main(){ return x; }")
    r = judge.judge(prob)
    assert r.verdict == "CE" and r.tests == [] and r.compile_log


def test_overall_is_first_failure(prob):
    # test sample-01 (a=1): lặp vô hạn → TLE; các test khác in sai → WA
    write_sol(prob, HDR + "int main(){long long a,b;cin>>a>>b; if(a==1){volatile int x=0; while(1) x++;} cout<<0;}")
    prob.time_limit_ms = 300
    r = judge.judge(prob)
    assert [t.verdict for t in r.tests] == ["TLE", "WA", "WA"]
    assert r.verdict == "TLE"


def test_re_and_message(prob):
    write_sol(prob, HDR + "int main(){ cerr << \"boom\"; return 1; }")
    r = judge.judge(prob)
    assert r.verdict == "RE" and "boom" in r.tests[0].message


def test_output_too_long_is_wa(prob):
    write_sol(prob, HDR + "int main(){ while(1) cout << \"xxxxxxxxxxxxxxxx\"; }")
    prob.time_limit_ms = 3000
    r = judge.judge(prob)
    assert r.tests[0].verdict == "WA" and "output quá dài" in r.tests[0].message


def test_notests(tmp_lib):
    p = problem.create(tmp_lib, "empty", "E", "pasted")
    r = judge.judge(p)
    assert r.verdict == "NOTESTS"
    assert problem.load(p.dir).status == "todo"


def test_cancel(prob):
    write_sol(prob, AC)
    ev = threading.Event()
    ev.set()
    r = judge.judge(prob, cancel=ev)
    assert r.verdict == "CANCELLED"
    assert problem.load(prob.dir).status == "todo"


def test_external_solution_unicode(prob, tmp_path):
    f = tmp_path / "vnoi" / "Đổi tiền.cpp"
    f.parent.mkdir()
    f.write_text(AC)
    prob.solution = str(f)
    assert judge.judge(prob).verdict == "AC"


def test_explicit_solution_does_not_touch_status(prob, tmp_path):
    f = tmp_path / "ref.cpp"
    f.write_text(AC)
    r = judge.judge(prob, solution=f, update_status=False)
    assert r.verdict == "AC"
    assert problem.load(prob.dir).status == "todo"


def test_missing_solution_file(prob):
    prob.solution = "khong-co.cpp"
    r = judge.judge(prob)
    assert r.verdict == "CE" and "khong-co.cpp" in r.compile_log


def test_ac_status_sticky(prob):
    write_sol(prob, AC)
    judge.judge(prob)
    write_sol(prob, HDR + "int main(){cout<<0;}")
    assert judge.judge(prob).verdict == "WA"
    assert problem.load(prob.dir).status == "ac"


def test_outputs_collected(prob):
    write_sol(prob, HDR + "int main(){long long a,b;cin>>a>>b;cout<<a-b;}")
    outs = {}
    judge.judge(prob, outputs=outs)
    assert outs["sample-01"] == b"-1" and set(outs) == {"sample-01", "01", "02"}
