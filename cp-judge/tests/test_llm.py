import json

from cp_judge import llm, problem


def test_build_args_tools():
    a = llm.build_args(None)
    tools = a[a.index("--allowedTools") + 1]
    assert "Bash(cpj:*)" in tools and "WebFetch" in tools and "Write" in tools
    assert "--resume" not in a
    assert "stream-json" in a


def test_build_args_resume():
    a = llm.build_args("X")
    assert a[a.index("--resume") + 1] == "X"


def test_workdir(tmp_lib):
    p = problem.create(tmp_lib, "a", "A", "pasted")
    # luôn là thư mục thư viện để Claude tạo được bài anh em và thư mục nháp
    assert llm.workdir(p) == str(tmp_lib)
    assert llm.workdir(None) == str(tmp_lib)


def test_build_args_add_dirs(tmp_path):
    a = llm.build_args(None, add_dirs=[str(tmp_path)])
    assert a[a.index("--add-dir") + 1] == str(tmp_path)


def test_parse_event_tool_labels():
    line = json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "cpj verify x --json"}}]}})
    assert llm.parse_event(line) == [("tool", "⚙ Chạy: cpj verify x --json")]
    line = json.dumps({"type": "result", "result": "xong", "session_id": "s", "is_error": False,
                       "duration_ms": 5})
    assert llm.parse_event(line) == [("result", "xong", "s", False, 5)]
