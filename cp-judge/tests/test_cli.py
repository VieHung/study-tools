import json
import shutil
from pathlib import Path

import pytest

from cp_judge import cli, problem

FIX = Path(__file__).parent / "fixtures"
AC = "#include <bits/stdc++.h>\nusing namespace std;\nint main(){long long a,b;cin>>a>>b;cout<<a+b;}"


@pytest.fixture
def lib(tmp_lib):
    shutil.copytree(FIX / "aplusb", tmp_lib / "aplusb")
    shutil.copytree(FIX / "maxsub", tmp_lib / "maxsub")
    (tmp_lib / "aplusb" / "main.cpp").write_text(AC)
    return tmp_lib


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_judge_json(lib, capsys):
    code, out, _ = run(capsys, "judge", "aplusb", "--json")
    d = json.loads(out)
    assert code == 0 and d["verdict"] == "AC" and len(d["tests"]) == 3


def test_judge_text_table(lib, capsys):
    code, out, _ = run(capsys, "judge", "aplusb")
    assert code == 0 and "sample-01" in out and "AC" in out


def test_judge_wa_exit1(lib, capsys):
    (lib / "aplusb" / "main.cpp").write_text("int main(){}")
    code, _, _ = run(capsys, "judge", "aplusb", "--json")
    assert code == 1


def test_unknown_slug_exit2(lib, capsys):
    code, _, err = run(capsys, "judge", "khong-co")
    assert code == 2 and "khong-co" in err


def test_gentest_gate_exit2(lib, capsys, tmp_path):
    spec = tmp_path / "s.toml"
    spec.write_text('[[group]]\nname="a"\ncount=1\nseed=1\nargs=["--n","3"]\n')
    code, _, err = run(capsys, "gentest", "maxsub", "--spec", str(spec))
    assert code == 2 and "chưa kiểm chứng" in err
    assert problem.get("maxsub").tests()[-1].name == "sample-01"


def test_verify_then_gentest(lib, capsys, tmp_path):
    code, out, _ = run(capsys, "verify", "maxsub", "--json")
    assert code == 0 and json.loads(out)["ok"] is True
    spec = tmp_path / "s.toml"
    spec.write_text('[[group]]\nname="a"\ncount=2\nseed=1\nargs=["--n","3"]\n')
    code, out, _ = run(capsys, "gentest", "maxsub", "--spec", str(spec), "--json")
    assert code == 0 and json.loads(out)["created"] == ["01", "02"]


def test_verify_mismatch_exit1(lib, capsys):
    d = lib / "maxsub" / "gen"
    shutil.copy(d / "sol_bug.cpp", d / "sol.cpp")
    code, out, _ = run(capsys, "verify", "maxsub", "--args", "--n", "3", "--json")
    d = json.loads(out)
    assert code == 1 and d["ok"] is False and d["mismatch"]["input"]


def test_new_from_dir(lib, capsys, tmp_path):
    src = tmp_path / "draft"
    shutil.copytree(FIX / "maxsub" / "gen", src / "gen")
    (src / "statement.md").write_text("# Đề\n")
    (src / "meta.toml").write_text('title = "Bài mới"\ntags = ["x"]\ntime_limit_ms = 2000\n')
    shutil.copytree(FIX / "maxsub" / "tests", src / "tests")
    code, out, _ = run(capsys, "new", "authored-moi", "--from", str(src), "--json")
    assert code == 0
    p = problem.get("authored-moi")
    assert p.source == "authored" and p.title == "Bài mới" and p.time_limit_ms == 2000
    assert (p.dir / "gen" / "sol.cpp").is_file() and (p.dir / "statement.md").is_file()
    assert [c.name for c in p.tests()] == ["sample-01"]
    assert not (p.dir / "meta.toml").exists()


def test_new_rejects_out_without_sample_prefix(lib, capsys, tmp_path):
    src = tmp_path / "draft"
    (src / "tests").mkdir(parents=True)
    (src / "statement.md").write_text("x")
    (src / "meta.toml").write_text('title = "X"\n')
    (src / "tests" / "01.in").write_text("1")
    (src / "tests" / "01.out").write_text("1")
    code, _, err = run(capsys, "new", "authored-x", "--from", str(src))
    assert code == 2 and ".out" in err


def test_new_pasted(lib, capsys):
    code, _, _ = run(capsys, "new", "pasted-abc", "--pasted", "--title", "ABC")
    assert code == 0 and problem.get("pasted-abc").source == "pasted"


def test_import_external(lib, capsys, tmp_path):
    f = tmp_path / "vnoi" / "Đổi tiền.cpp"
    f.parent.mkdir()
    f.write_text(AC)
    code, _, _ = run(capsys, "import", str(f), "--slug", "aplusb")
    assert code == 0
    assert problem.get("aplusb").solution == str(f.resolve())
    assert f.read_text() == AC


def test_list_filter(lib, capsys):
    code, out, _ = run(capsys, "list", "--tag", "chap4-dp", "--json")
    assert [p["slug"] for p in json.loads(out)] == ["maxsub"]


def test_show(lib, capsys):
    code, out, _ = run(capsys, "show", "maxsub", "--json")
    d = json.loads(out)
    assert d["slug"] == "maxsub" and d["tests"] == ["sample-01"] and "gen/sol.cpp" in d["files"]


def test_stress(lib, capsys):
    shutil.copy(lib / "maxsub" / "gen" / "sol_bug.cpp", lib / "maxsub" / "main.cpp")
    code, out, _ = run(capsys, "stress", "maxsub", "--rounds", "300", "--args", "--n", "3", "--json")
    assert code == 1 and json.loads(out)["mismatch"]["expected"]


def test_mark_ac(lib, capsys):
    code, _, _ = run(capsys, "mark-ac", "maxsub", str(lib / "maxsub" / "gen" / "sol.cpp"), "--yes")
    assert code == 0 and problem.get("maxsub").verified["level"] == "user-ac"
