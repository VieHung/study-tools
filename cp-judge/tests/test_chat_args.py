import os
import shutil

from cp_judge import problem
from cp_judge.judge import JudgeReport, TestVerdict

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from cp_judge.ui.chat import build_context, child_env  # noqa: E402


def test_prefill_builds_context(tmp_lib):
    p = problem.create(tmp_lib, "vnoj-lem3", "TRIP", "vnoj")
    rep = JudgeReport("WA", tests=[TestVerdict("sample-01", "WA", 3, "token 1: mong đợi '8', nhận '7'", True)])
    ctx = build_context(p, rep, include_report=True)
    assert "vnoj-lem3" in ctx and str(p.solution_path()) in ctx and str(p.dir) in ctx
    assert "WA" in ctx and "mong đợi '8'" in ctx
    assert "mong đợi" not in build_context(p, rep, include_report=False)


def test_context_without_problem(tmp_lib):
    assert str(tmp_lib) in build_context(None, None, include_report=True)


def test_child_env_has_cpj_and_library(tmp_lib):
    env = child_env()
    assert env["CPJ_HOME"] == str(tmp_lib)
    first = env["PATH"].split(os.pathsep)[0]
    assert shutil.which("cpj", path=first)
