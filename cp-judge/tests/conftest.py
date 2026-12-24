import pytest


@pytest.fixture
def tmp_lib(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    data = tmp_path / "data"
    monkeypatch.setenv("CPJ_HOME", str(lib))
    monkeypatch.setenv("CP_JUDGE_DATA", str(data))
    return lib
