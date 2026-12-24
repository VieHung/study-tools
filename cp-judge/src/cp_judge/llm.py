"""Gọi Claude Code CLI (`claude -p`, subscription đang đăng nhập) — chỉ khi người dùng bấm nút/hỏi.

Claude làm việc với bài qua lệnh `cpj` và các skill cpj-* (cài trong ~/.claude/skills).
Phần chấm bài không bao giờ đi qua đây.
"""
from __future__ import annotations

import json
import shutil

from . import problem as _problem, proc
from .problem import Problem

# Không có python3/g++: mọi việc chạy code đi qua `cpj` (verify, gentest, samples, stress), nên
# Claude không thể tự sinh file đáp án. Test sinh ra (tests/NN.out) bị chặn ghi trực tiếp, và
# `cpj mark-ac` (tự chứng nhận sol) chỉ người dùng được làm — qua nút trong app.
ALLOWED_TOOLS = "Read,Write,Edit,Glob,Grep,Bash(cpj:*),Bash(mkdir:*),Bash(ls:*),WebSearch,WebFetch,Skill"
DISALLOWED_TOOLS = ("Bash(cpj mark-ac:*),Write(**/tests/[0-9]*.out),Edit(**/tests/[0-9]*.out),"
                    "Write(**/tests/[0-9]*.in),Edit(**/tests/[0-9]*.in)")

SYSTEM_HINT = (
    "Bạn là trợ lý luyện thuật toán cho người Việt. Trả lời bằng tiếng Việt, ngắn gọn, "
    "giữ nguyên thuật ngữ tiếng Anh (chú thích tiếng Việt khi cần). Dùng Markdown; công thức LaTeX trong "
    "$...$. Mọi thao tác với bài tập đi qua lệnh `cpj` (xem `cpj --help`) và các skill cpj-tao-bai, "
    "cpj-sinh-test, cpj-ly-thuyet, cpj-tim-bai. TUYỆT ĐỐI KHÔNG tự viết file .out: đáp án chỉ được sinh "
    "bằng `cpj gentest` từ sol đã kiểm chứng. Không sửa file lời giải của người dùng trừ khi được yêu cầu."
)


class ClaudeError(Exception):
    pass


def default_add_dirs() -> list[str]:
    """Cho Claude đọc slide môn học nếu có thư mục slides/ cạnh thư viện (không mở quyền ghi vào chỗ khác),
    và các skill kèm theo bản đóng gói."""
    d = _problem.library_root().parent / "slides"
    skills = proc.bundled_skills_dir()
    return ([str(d)] if d.is_dir() else []) + ([skills] if skills else [])


def available(cmd: str = "claude") -> bool:
    return shutil.which(cmd) is not None


def workdir(p: "Problem | None") -> str:
    """Luôn là thư mục thư viện (kể cả khi đang mở một bài): Claude cần tạo được bài mới cạnh bài
    hiện tại và thư mục nháp .drafts/, mà `claude -p` chỉ cho ghi trong thư mục làm việc."""
    root = _problem.library_root()
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


def build_args(session_id: str | None, stream: bool = True, add_dirs: list[str] = ()) -> list[str]:
    args = ["-p", "--output-format", "stream-json" if stream else "json",
            "--allowedTools", ALLOWED_TOOLS, "--disallowedTools", DISALLOWED_TOOLS,
            "--append-system-prompt", SYSTEM_HINT]
    for d in add_dirs:
        args += ["--add-dir", d]
    if stream:
        args += ["--verbose", "--include-partial-messages"]
    if session_id:
        args += ["--resume", session_id]
    return args


def describe_tool(name: str, inp: dict) -> str:
    if name == "WebSearch":
        return f"🔎 Tìm web: {inp.get('query', '')}"
    if name == "WebFetch":
        return f"🌐 Đọc: {inp.get('url', '')}"
    if name == "Bash":
        return f"⚙ Chạy: {str(inp.get('command', ''))[:160]}"
    if name in ("Write", "Edit"):
        return f"✎ Ghi: {inp.get('file_path', '')}"
    if name == "Read":
        return f"📄 Đọc file: {inp.get('file_path', '')}"
    if name == "Skill":
        return f"🧩 Skill: {inp.get('skill', '')}"
    return f"🛠 {name}"


def parse_event(line: str) -> list[tuple]:
    """Một dòng stream-json → các sự kiện cho giao diện:
    ("session", id) · ("thinking",) · ("segment",) · ("text", delta) · ("tool", nhãn) ·
    ("tool_result",) · ("result", text, session_id, is_error, duration_ms)
    """
    try:
        d = json.loads(line)
    except ValueError:
        return []
    t = d.get("type")
    out: list[tuple] = []
    if t == "system" and d.get("subtype") == "init" and d.get("session_id"):
        out.append(("session", d["session_id"]))
    elif t == "stream_event":
        e = d.get("event") or {}
        et = e.get("type")
        if et == "content_block_start":
            bt = (e.get("content_block") or {}).get("type")
            if bt in ("thinking", "redacted_thinking"):
                out.append(("thinking",))
            elif bt == "text":
                out.append(("segment",))
        elif et == "content_block_delta":
            delta = e.get("delta") or {}
            if delta.get("type") == "text_delta" and delta.get("text"):
                out.append(("text", delta["text"]))
    elif t == "assistant":
        for b in (d.get("message") or {}).get("content") or []:
            if b.get("type") in ("tool_use", "server_tool_use"):
                out.append(("tool", describe_tool(b.get("name", ""), b.get("input") or {})))
    elif t == "user":
        for b in (d.get("message") or {}).get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                out.append(("tool_result",))
    elif t == "result":
        out.append(("result", d.get("result") or "", d.get("session_id"), bool(d.get("is_error")),
                    d.get("duration_ms") or 0))
    return out
