"""Đường dẫn dữ liệu và cài đặt người dùng."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .proc import base_data_dir

APP_NAME = "Quiz Judge"
# Đổi trong app (Thêm → Đổi thư mục thư viện…), bằng QJ_HOME, hoặc trường library_root.
DEFAULT_LIBRARY = Path.home() / "Documents" / "quiz-judge"
# Thư mục đề thi gốc (PDF/ảnh) để Claude soạn đề: app nhớ thư mục chọn gần nhất (source_dir), hoặc đặt QJ_SOURCES.
DEFAULT_SOURCES = Path.home() / "Documents" / "de-thi"


def data_dir() -> Path:
    base = os.environ.get("QUIZ_JUDGE_DATA")
    if base:
        p = Path(base).expanduser()
    else:
        p = base_data_dir() / "quiz-judge"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Settings:
    library_root: str = ""
    source_dir: str = ""
    theme: str = "system"  # system | light | dark
    claude_cmd: str = "claude"
    ai_provider: str = ""  # "" = tự chọn | claude-cli | claude | chatgpt | gemini (chat web)
    window_geometry: str = ""
    window_state: str = ""
    side_widths: list = field(default_factory=lambda: [300, 400])  # cột trái, cột phải

    @staticmethod
    def default_library() -> Path:
        return DEFAULT_LIBRARY

    def sources(self) -> Path:
        env = os.environ.get("QJ_SOURCES")
        if env:
            return Path(env).expanduser()
        return Path(self.source_dir).expanduser() if self.source_dir else DEFAULT_SOURCES

    @classmethod
    def load(cls) -> "Settings":
        f = data_dir() / "settings.json"
        s = cls()
        if f.exists():
            try:
                raw = json.loads(f.read_text(encoding="utf-8"))
                for k, v in raw.items():
                    if hasattr(s, k):
                        setattr(s, k, v)
            except (OSError, ValueError):
                pass
        return s

    def save(self) -> None:
        f = data_dir() / "settings.json"
        f.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
