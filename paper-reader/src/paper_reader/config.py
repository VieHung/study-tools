"""Đường dẫn dữ liệu và cài đặt người dùng."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .proc import base_data_dir

APP_NAME = "Paper Reader"
USER_AGENT = "PaperReader/0.2 (desktop research reader)"


def data_dir() -> Path:
    base = os.environ.get("PAPER_READER_HOME")
    if base:
        p = Path(base).expanduser()
    else:
        p = base_data_dir() / "paper-reader"
    p.mkdir(parents=True, exist_ok=True)
    return p


def papers_dir() -> Path:
    p = data_dir() / "papers"
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "library.sqlite3"


DEFAULT_COLORS = {
    "Vàng": "#ffd54f",
    "Xanh lá": "#81c784",
    "Xanh dương": "#64b5f6",
    "Hồng": "#f48fb1",
}


@dataclass
class Settings:
    theme: str = "system"  # system | light | dark
    invert_pdf_in_dark: bool = False
    translator: str = "google"  # google | off
    claude_cmd: str = "claude"
    ai_provider: str = ""  # "" = tự chọn | claude-cli | claude | chatgpt | gemini (chat web)
    highlight_colors: dict = field(default_factory=lambda: dict(DEFAULT_COLORS))
    default_color: str = "#ffd54f"
    window_geometry: str = ""
    window_state: str = ""
    side_widths: list = field(default_factory=lambda: [300, 400])  # cột trái, cột phải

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
