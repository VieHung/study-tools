"""Gọi Claude Code CLI (`claude -p`, subscription đang đăng nhập) — chỉ khi người dùng bấm nút/hỏi.

Claude làm việc với đề qua lệnh `qj` và các skill qj-* (cài trong ~/.claude/skills).
Phần chấm điểm không bao giờ đi qua đây.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from . import library, proc
from .config import Settings

# Claude được đọc tài liệu gốc (Read; `qj pdf` để lấy chữ / render / cắt ảnh — chỉ ghi được .png trong thư viện,
# ngoài .qj/), chạy `qj` (validate/new/check/calc/flag…). Không có python/shell tuỳ ý, không gọi thẳng poppler
# (pdftotext/pdftoppm ghi được ra mọi đường dẫn). Xác nhận đáp án là việc của người dùng: chặn `qj confirm`
# (cả dạng `qj --json confirm`; ngoài ra `qj confirm` tự từ chối khi thấy QJ_CLAUDE/CLAUDECODE) và mọi ghi vào .qj/.
ALLOWED_TOOLS = "Read,Write,Edit,Glob,Grep,Bash(qj:*),Bash(mkdir:*),Bash(ls:*),WebSearch,WebFetch,Skill"
DISALLOWED_TOOLS = "Bash(qj confirm:*),Bash(qj --json confirm:*),Write(**/.qj/**),Edit(**/.qj/**)"


def _rule_path(d: str) -> str:
    """Đường dẫn tuyệt đối trong luật quyền của Claude Code: kiểu POSIX, `C:\\x` viết là `/c/x`."""
    d = d.replace("\\", "/").rstrip("/") if re.match(r"[A-Za-z]:", d) else d.rstrip("/")
    return f"/{d[0].lower()}{d[2:]}" if re.match(r"[A-Za-z]:", d) else d


def disallowed(add_dirs: list[str] = ()) -> str:
    """Thư mục đề thi gốc chỉ được đọc."""
    extra = [f"{t}(/{_rule_path(d)}/**)" for d in add_dirs for t in ("Write", "Edit")]
    return ",".join([DISALLOWED_TOOLS, *extra])


SYSTEM_HINT = (
    "Bạn là trợ lý ôn thi cho người Việt, làm việc với app Quiz Judge. Trả lời bằng tiếng "
    "Việt, ngắn gọn, giữ nguyên thuật ngữ tiếng Anh (chú thích tiếng Việt khi cần). Dùng Markdown; công thức "
    "LaTeX trong $...$. Đề lưu ở dạng quiz.toml (xem `qj format`); mọi thao tác đi qua lệnh `qj` (`qj --help`) "
    "và các skill qj-soan-de, qj-giai-thich, qj-kiem-tra, qj-tao-de. Đáp án số phải tính bằng `qj calc`, "
    "không tính nhẩm. Mỗi lệnh Bash chỉ chạy MỘT lệnh đơn (không dùng ;, &&, |, vòng for, biến shell hay cd — lệnh ghép bị từ chối); thư mục làm việc đã là thư viện đề. Chỉ ghi key_by = \"doc\" khi tài liệu gốc thể hiện rõ đáp án. KHÔNG được xác nhận đáp án "
    "thay người dùng; nếu nghi đáp án sai thì dùng `qj flag`."
)


class ClaudeError(Exception):
    pass


def default_add_dirs(settings: Settings | None = None) -> list[str]:
    """Cho Claude đọc thư mục đề thi gốc (PDF/ảnh) và các skill kèm theo bản đóng gói."""
    d = (settings or Settings.load()).sources()
    skills = proc.bundled_skills_dir()
    return ([str(d)] if d.is_dir() else []) + ([skills] if skills else [])


def available(cmd: str = "claude") -> bool:
    return shutil.which(cmd) is not None


def workdir() -> str:
    """Luôn là thư mục thư viện: Claude cần tạo đề mới và thư mục nháp .drafts/ ở đây."""
    root = library.library_root()
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


def build_args(session_id: str | None, stream: bool = True, add_dirs: list[str] = ()) -> list[str]:
    # --permission-mode default: chỉ ALLOWED_TOOLS được chạy, kể cả khi settings của người dùng đặt chế độ "auto"
    # (auto tự cho phép thêm lệnh "an toàn" như pdftotext — vượt qua cổng .qj/).
    args = ["-p", "--permission-mode", "default", "--output-format", "stream-json" if stream else "json",
            "--allowedTools", ALLOWED_TOOLS, "--disallowedTools", disallowed(add_dirs),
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
        return f"✎ Ghi: {Path(str(inp.get('file_path', ''))).name}"
    if name == "Read":
        return f"📄 Đọc: {Path(str(inp.get('file_path', ''))).name}"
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
