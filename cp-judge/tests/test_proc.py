"""Chạy trong bản đóng gói: môi trường sạch, Python kèm app, bài mẫu lần đầu."""
import os
import subprocess
import sys
from pathlib import Path

from cp_judge import library, problem, proc

SEED = Path(__file__).parent.parent / "seed"


def test_restore_env(monkeypatch):
    monkeypatch.setattr(proc, "FROZEN", True)
    monkeypatch.setattr(proc, "WIN", False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/x")
    proc.restore_env()
    assert os.environ["LD_LIBRARY_PATH"] == "/usr/x" and "LD_LIBRARY_PATH_ORIG" not in os.environ
    proc.restore_env()                                   # máy vốn không đặt biến này
    assert "LD_LIBRARY_PATH" not in os.environ


def test_run_python_is_internal(tmp_path):
    f = tmp_path / "gen.py"
    f.write_text("import sys\nprint('đủ dấu', sys.argv[1], __name__)", encoding="utf-8")
    cmd = [sys.executable, "-c", "import sys; from cp_judge.cli import main; sys.exit(main())", "run-python", str(f), "7"]
    env = {k: v for k, v in proc.python_env().items() if k != "CPJ_RUN_PYTHON"}
    assert subprocess.run(cmd, env=env, capture_output=True).returncode == 2
    r = subprocess.run(cmd, env=proc.python_env(), capture_output=True)
    assert r.returncode == 0 and r.stdout.decode("utf-8").split() == ["đủ", "dấu", "7", "__main__"]


def test_seed_first_run(tmp_path, monkeypatch):
    root = tmp_path / "Thư viện" / "cp"
    monkeypatch.setenv("CPJ_HOME", str(root))
    monkeypatch.setattr(proc, "bundle_dir", lambda: SEED.parent)
    library.seed_first_run()
    assert {p.name for p in root.iterdir()} == {d.name for d in SEED.iterdir()}
    assert problem.get("ttud-tsp").tests()
    (root / "ttud-tsp" / "main.cpp").write_text("của tôi", encoding="utf-8")
    library.seed_first_run()                             # đã có thư viện → không đụng vào
    assert (root / "ttud-tsp" / "main.cpp").read_text(encoding="utf-8") == "của tôi"


def test_replace_file_retries_when_windows_holds_the_file(tmp_path, monkeypatch):
    import os
    import pytest
    from cp_judge import proc
    real, calls = os.replace, []

    def busy(a, b):
        calls.append(1)
        if len(calls) < 4:
            raise PermissionError(5, "Access is denied")
        real(a, b)
    monkeypatch.setattr(proc, "WIN", True)
    monkeypatch.setattr(proc.os, "replace", busy)
    (tmp_path / "a").write_text("mới")
    proc.replace_file(tmp_path / "a", tmp_path / "b")
    assert (tmp_path / "b").read_text() == "mới" and len(calls) == 4
    monkeypatch.setattr(proc, "WIN", False)
    calls.clear()
    with pytest.raises(PermissionError):                # Linux: lỗi quyền là lỗi thật → báo ngay
        proc.replace_file(tmp_path / "b", tmp_path / "c")
