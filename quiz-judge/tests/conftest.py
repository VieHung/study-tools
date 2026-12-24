import pytest


@pytest.fixture
def tmp_lib(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    monkeypatch.setenv("QJ_HOME", str(lib))
    monkeypatch.setenv("QUIZ_JUDGE_DATA", str(tmp_path / "data"))
    # test chạy như người dùng (không phải trong phiên Claude) — `qj confirm` kiểm tra hai biến này
    monkeypatch.delenv("CLAUDECODE", raising=False)
    monkeypatch.delenv("QJ_CLAUDE", raising=False)
    return lib
