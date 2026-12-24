import shutil
from pathlib import Path

import pytest

from cp_judge import problem, verify

FIX = Path(__file__).parent / "fixtures" / "maxsub"


@pytest.fixture
def prob(tmp_lib):
    shutil.copytree(FIX, tmp_lib / "maxsub")
    return problem.load(tmp_lib / "maxsub")


def use_bug(p):
    shutil.copy(p.dir / "gen" / "sol_bug.cpp", p.dir / "gen" / "sol.cpp")


def write_spec(tmp_path, text):
    f = tmp_path / "spec.toml"
    f.write_text(text)
    return f


SPEC = """
[[group]]
name = "small"
count = 3
seed = 100
args = ["--n", "5"]

[[group]]
name = "big"
count = 2
seed = 200
args = ["--n", "200000", "--v", "1000000000"]
"""


def test_verify_ok_sets_level(prob):
    r = verify.verify(prob)
    assert r.ok and r.samples_ok and r.rounds == 200 and r.mismatch is None
    v = problem.load(prob.dir).verified
    assert v["level"] == "sol=brute" and v["rounds"] == 200 and v["date"]


def test_verify_detects_bug(prob):
    use_bug(prob)
    r = verify.verify(prob, args=["--n", "3"])
    assert r.ok is False and r.samples_ok is True
    assert r.mismatch is not None and r.mismatch.expected != r.mismatch.got
    assert problem.load(prob.dir).verified["level"] == "sol=samples"


def test_verify_requires_samples(prob):
    (prob.dir / "tests" / "sample-01.out").write_text("6\n")
    r = verify.verify(prob)
    assert r.samples_ok is False and r.rounds == 0 and r.ok is False
    assert problem.load(prob.dir).verified["level"] == "none"


def test_verify_no_brute_only_samples(prob):
    (prob.dir / "gen" / "brute.py").unlink()
    r = verify.verify(prob)
    assert r.ok is False and r.samples_ok is True
    assert problem.load(prob.dir).verified["level"] == "sol=samples"


def test_verify_downgrades_after_sol_change(prob):
    verify.verify(prob, rounds=20)
    use_bug(prob)
    verify.verify(prob, args=["--n", "3"])
    assert problem.load(prob.dir).verified["level"] != "sol=brute"


def test_gentest_gate_refuses(prob, tmp_path):
    prob.verified = {"level": "sol=samples", "rounds": 0, "date": ""}
    prob.save()
    with pytest.raises(verify.GateError):
        verify.gentest(prob, write_spec(tmp_path, SPEC))
    assert [c.name for c in prob.tests()] == ["sample-01"]


def test_gentest_gate_needs_200_rounds(prob, tmp_path):
    verify.verify(prob, rounds=50)
    with pytest.raises(verify.GateError):
        verify.gentest(problem.load(prob.dir), write_spec(tmp_path, SPEC))


def test_gentest_gate_rejects_stale_sol(prob, tmp_path):
    verify.verify(prob)
    use_bug(prob)  # sol bị sửa sau khi verify → không còn được tin
    with pytest.raises(verify.GateError):
        verify.gentest(problem.load(prob.dir), write_spec(tmp_path, SPEC))


def test_gentest_writes_from_sol(prob, tmp_path):
    verify.verify(prob)
    p = problem.load(prob.dir)
    names = verify.gentest(p, write_spec(tmp_path, SPEC))
    assert names == ["01", "02", "03", "04", "05"]
    from cp_judge import runner
    sol = runner.compile_source(p.dir / "gen" / "sol.cpp")
    for n in names:
        inp = (p.dir / "tests" / f"{n}.in").read_bytes()
        out = runner.run(sol.argv, inp, 5000, 256).stdout
        assert (p.dir / "tests" / f"{n}.out").read_bytes() == out
    more = verify.gentest(p, write_spec(tmp_path, SPEC))
    assert more == ["06", "07", "08", "09", "10"]
    import tomllib
    rec = tomllib.loads((p.dir / "gen" / "tests.toml").read_text())
    assert rec["verify"]["args"] == ["--n", "5"]
    assert len(rec["generated"]) == 10
    assert rec["generated"][3] == {"name": "04", "group": "big", "seed": 200,
                                   "args": ["--n", "200000", "--v", "1000000000"]}


def test_gentest_user_ac(prob, tmp_path):
    verify.mark_user_ac(prob, prob.dir / "gen" / "sol.cpp")
    assert problem.load(prob.dir).verified["level"] == "user-ac"
    assert verify.gentest(problem.load(prob.dir), write_spec(tmp_path, SPEC))


def test_deterministic(prob):
    a = verify.gen_input(prob, 7, ["--n", "50"])
    assert a == verify.gen_input(prob, 7, ["--n", "50"]) and a


def test_stress_finds_user_bug(prob):
    shutil.copy(prob.dir / "gen" / "sol_bug.cpp", prob.dir / "main.cpp")
    m = verify.stress(prob, rounds=300, args=["--n", "3"])
    assert m is not None and m.expected != m.got and m.input


def test_stress_correct_user(prob):
    shutil.copy(prob.dir / "gen" / "sol.cpp", prob.dir / "main.cpp")
    assert verify.stress(prob, rounds=300, args=["--n", "3"]) is None
