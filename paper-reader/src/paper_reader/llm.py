"""Hỏi đáp nhanh với Claude qua CLI `claude -p` (dùng subscription đang đăng nhập).

Đây là tính năng phụ: chỉ chạy khi người dùng chủ động đặt câu hỏi.
Chế độ stream (`--output-format stream-json`) cho phép hiện tiến trình: đang suy nghĩ,
đang tìm web, chữ chạy dần. CLI không trả về nội dung suy nghĩ, chỉ báo là đang suy nghĩ.
"""
from __future__ import annotations

import json
import shutil
import subprocess

from .config import data_dir
from .proc import NO_WINDOW

SYSTEM_HINT = (
    "Bạn là trợ lý đọc bài báo khoa học (IT/AI) cho người Việt. Trả lời bằng tiếng Việt, ngắn gọn, "
    "giữ nguyên thuật ngữ chuyên ngành tiếng Anh và chú thích nghĩa tiếng Việt trong ngoặc khi cần. "
    "Dùng Markdown; công thức viết bằng LaTeX trong $...$ hoặc $$...$$. "
    "Nếu dùng thông tin từ web, ghi nguồn (link)."
)


class ClaudeError(Exception):
    pass


def available(cmd: str = "claude") -> bool:
    return shutil.which(cmd) is not None


def workdir() -> str:
    w = data_dir() / "claude-workdir"
    w.mkdir(exist_ok=True)
    return str(w)


def build_prompt(question: str, context: str = "") -> str:
    return question if not context else f"{question}\n\n<context>\n{context}\n</context>"


def build_args(session_id: str | None = None, stream: bool = True) -> list[str]:
    args = ["-p", "--output-format", "stream-json" if stream else "json",
            "--allowedTools", "WebSearch,WebFetch",
            "--append-system-prompt", SYSTEM_HINT]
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
    return f"🛠 {name}"


def parse_event(line: str) -> list[tuple]:
    """Chuyển một dòng stream-json thành các sự kiện đơn giản cho giao diện:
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


def ask(question: str, context: str = "", session_id: str | None = None,
        cmd: str = "claude", timeout: int = 300) -> tuple[str, str | None]:
    """Bản không stream (dùng cho script/kiểm thử). Trả về (câu trả lời, session_id)."""
    exe = shutil.which(cmd)
    if not exe:
        raise ClaudeError(f"Không tìm thấy lệnh `{cmd}`. Cài Claude Code và đăng nhập trước.")
    try:
        p = subprocess.run([exe, *build_args(session_id, stream=False)],
                           input=build_prompt(question, context), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, cwd=workdir(), **NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise ClaudeError("Claude trả lời quá lâu (timeout).") from e
    out = p.stdout.strip()
    try:
        data = json.loads(out.splitlines()[-1]) if out else {}
    except ValueError:
        data = {}
    if p.returncode != 0 or data.get("is_error"):
        msg = data.get("result") or p.stderr.strip() or out or f"exit {p.returncode}"
        raise ClaudeError(f"Claude lỗi: {msg[:500]}")
    return data.get("result", out), data.get("session_id")
