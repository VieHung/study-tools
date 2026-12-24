"""Kiểu dữ liệu chung và tiện ích chuyển HTML đề bài → Markdown."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter


@dataclass
class Fetched:
    source: str
    code: str
    url: str
    title: str
    statement_md: str
    samples: list[tuple[str, str]] = field(default_factory=list)
    time_limit_ms: int = 1000
    memory_mb: int = 256


class FetchError(Exception):
    pass


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def html_to_md(node: Tag | str) -> str:
    md = MarkdownConverter(escape_underscores=False, escape_asterisks=False,
                           heading_style="ATX", code_language="").convert(str(node))
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md.strip() + "\n"


def pre_text(pre: Tag) -> str:
    """Text của một khối <pre>. Codeforces bản mới chia mỗi dòng thành một <div>."""
    lines = pre.select("div.test-example-line")
    if lines:
        text = "\n".join(d.get_text() for d in lines)
    else:
        text = pre.get_text()
    text = text.replace("\r\n", "\n").lstrip("\n")
    return text if text.endswith("\n") else text + "\n"


def parse_time_ms(s: str) -> int:
    m = re.search(r"([\d.,]+)\s*(ms|s|sec|second|seconds|giây)?\b", s)
    if not m:
        return 1000
    v = float(m.group(1).replace(",", "."))
    return int(round(v if m.group(2) == "ms" else v * 1000))


def parse_memory_mb(s: str) -> int:
    m = re.search(r"([\d.,]+)\s*(K|M|G)?", s, re.I)
    if not m:
        return 256
    v = float(m.group(1).replace(",", "."))
    unit = (m.group(2) or "M").upper()
    return int(v / 1024) if unit == "K" else int(v * 1024) if unit == "G" else int(v)


def pair_samples(ins: list[str], outs: list[str]) -> list[tuple[str, str]]:
    return list(zip(ins, outs))
