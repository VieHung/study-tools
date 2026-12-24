"""Đường dẫn dữ liệu và cài đặt người dùng."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from .proc import base_data_dir

APP_NAME = "CP Judge"
USER_AGENT = "cp-judge/0.2"
# Đổi trong app (nút Thư mục thư viện…), bằng CPJ_HOME, hoặc trường library_root.
DEFAULT_LIBRARY = Path.home() / "Documents" / "cp-judge"
DEFAULT_CXX_FLAGS = "-std=c++17 -O2 -pipe"


def data_dir() -> Path:
    base = os.environ.get("CP_JUDGE_DATA")
    if base:
        p = Path(base).expanduser()
    else:
        p = base_data_dir() / "cp-judge"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Settings:
    library_root: str = ""
    cxx_flags: str = DEFAULT_CXX_FLAGS
    theme: str = "system"  # system | light | dark
    claude_cmd: str = "claude"
    ai_provider: str = ""  # "" = tự chọn | claude-cli | claude | chatgpt | gemini (chat web)
    window_geometry: str = ""
    window_state: str = ""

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
