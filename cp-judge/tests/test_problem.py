from pathlib import Path

from cp_judge import problem


def test_create_and_load_roundtrip(tmp_lib):
    p = problem.create(tmp_lib, "vnoj-lem3", "TRIP", "vnoj", time_limit_ms=1000, tags=["chap4-dp"])
    d = tmp_lib / "vnoj-lem3"
    assert (d / "problem.toml").is_file()
    assert (d / "tests").is_dir()
    assert "int main" in (d / "main.cpp").read_text()
    q = problem.load(d)
    assert q.slug == "vnoj-lem3" and q.title == "TRIP" and q.source == "vnoj"
    assert q.time_limit_ms == 1000 and q.tags == ["chap4-dp"]
    assert q.checker == "tokens" and q.status == "todo"
    assert q.verified["level"] == "none"
    assert p.dir == d


def test_create_keeps_existing_main(tmp_lib):
    d = tmp_lib / "x"
    d.mkdir()
    (d / "main.cpp").write_text("// mine")
    problem.create(tmp_lib, "x", "X", "pasted")
    assert (d / "main.cpp").read_text() == "// mine"


def test_tests_order(tmp_lib):
    p = problem.create(tmp_lib, "t", "T", "pasted")
    for n in ["sample-02", "sample-01", "10", "2"]:
        (p.dir / "tests" / f"{n}.in").write_text("1")
        (p.dir / "tests" / f"{n}.out").write_text("1")
    (p.dir / "tests" / "orphan.in").write_text("1")
    cases = p.tests()
    assert [c.name for c in cases] == ["sample-01", "sample-02", "2", "10"]
    assert [c.sample for c in cases] == [True, True, False, False]


def test_solution_path_external(tmp_lib):
    p = problem.create(tmp_lib, "s", "S", "pasted")
    assert p.solution_path() == p.dir / "main.cpp"
    p.solution = "~/x/Đổi tiền.cpp"
    assert p.solution_path() == Path.home() / "x" / "Đổi tiền.cpp"


def test_save_persists(tmp_lib):
    p = problem.create(tmp_lib, "s", "S", "pasted")
    p.status = "ac"
    p.verified = {"level": "sol=brute", "rounds": 200, "date": "2026-11-19"}
    p.save()
    q = problem.load(p.dir)
    assert q.status == "ac" and q.verified["rounds"] == 200


def test_slugify():
    assert problem.slugify("vnoj", "lem3") == "vnoj-lem3"
    assert problem.slugify("codeforces", "1234A") == "cf-1234a"
    assert problem.slugify("atcoder", "abc180_e") == "atc-abc180-e"
    assert problem.slugify("authored", "Nhánh cận CBUS") == "authored-nhanh-can-cbus"
    assert problem.slugify("pasted", "Đường đi") == "pasted-duong-di"


def test_library_root_env(tmp_lib):
    assert problem.library_root() == tmp_lib


def test_list_and_get(tmp_lib):
    problem.create(tmp_lib, "b", "B", "pasted")
    problem.create(tmp_lib, "a", "A", "pasted")
    (tmp_lib / "not-a-problem").mkdir()
    assert [p.slug for p in problem.list_problems()] == ["a", "b"]
    assert problem.get("a").title == "A"
    import pytest
    with pytest.raises(KeyError):
        problem.get("zzz")
