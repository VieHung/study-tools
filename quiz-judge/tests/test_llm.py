import json
import re
from pathlib import Path

from quiz_judge import llm


def test_permissions_block_confirm_and_state():
    args = llm.build_args("sid", add_dirs=["/x"])
    allowed = args[args.index("--allowedTools") + 1]
    denied = args[args.index("--disallowedTools") + 1]
    assert "Bash(qj:*)" in allowed and "pdftoppm" not in allowed
    assert "python" not in allowed and "Bash(rm" not in allowed
    assert "Bash(qj confirm:*)" in denied and "Write(**/.qj/**)" in denied and "Edit(**/.qj/**)" in denied
    assert args[args.index("--permission-mode") + 1] == "default"
    assert args[args.index("--resume") + 1] == "sid" and args[args.index("--add-dir") + 1] == "/x"


def test_parse_events():
    ev = llm.parse_event(json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": "Bash", "input": {"command": "qj validate x"}}]}}))
    assert ev == [("tool", "⚙ Chạy: qj validate x")]
    ev = llm.parse_event(json.dumps({"type": "result", "result": "ok", "session_id": "s", "duration_ms": 5}))
    assert ev == [("result", "ok", "s", False, 5)]
    assert llm.parse_event("not json") == []


def test_skills_reference_real_commands():
    """Mọi lệnh `qj <sub>` nhắc tới trong skill / đặc tả đều tồn tại."""
    from quiz_judge.cli import FORMAT_FILE, build_parser
    subs = set(build_parser()._subparsers._group_actions[0].choices)
    root = Path(__file__).parent.parent / "skills"
    names = set()
    files = list(root.glob("*/SKILL.md"))
    assert len(files) == 4
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert text.startswith("---\nname: " + f.parent.name + "\n")
        names |= set(re.findall(r"`qj ([a-z]+)", text))
    names |= set(re.findall(r"^qj ([a-z]+)", FORMAT_FILE.read_text(encoding="utf-8"), re.M))
    assert names and names <= subs, names - subs
