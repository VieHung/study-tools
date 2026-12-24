"""VNOJ (oj.vnoi.info): đề nằm trong div.content-description, công thức dạng ~...~."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .common import Fetched, FetchError, html_to_md, parse_memory_mb, parse_time_ms, pre_text, soup

SAMPLE_IN = re.compile(r"^(sample\s*input|input\s*mẫu|dữ liệu\s*mẫu|ví dụ\s*input)", re.I)
SAMPLE_OUT = re.compile(r"^(sample\s*output|output\s*mẫu|kết quả\s*mẫu|ví dụ\s*output)", re.I)


def code_from_url(url: str) -> str:
    m = re.search(r"/problem/([^/?#]+)", urlparse(url).path)
    if not m:
        raise FetchError(f"Không nhận ra mã bài trong link VNOJ: {url}")
    return m.group(1)


def _info(s, keys: tuple[str, ...]) -> str:
    for e in s.select(".problem-info-entry"):
        name = e.select_one(".pi-name")
        val = e.select_one(".pi-value")
        if name and val and any(k in name.get_text().lower() for k in keys):
            return val.get_text(" ", strip=True)
    return ""


def parse(url: str, html: str) -> Fetched:
    s = soup(html)
    desc = s.select_one("div.content-description")
    if desc is None:
        raise FetchError("Không tìm thấy nội dung đề (div.content-description) trên trang VNOJ.")
    for junk in desc.select("iframe, script, style, .comments, button"):
        junk.decompose()
    title_el = s.select_one(".problem-title h2") or s.select_one("h2")
    title = title_el.get_text(strip=True) if title_el else code_from_url(url)

    ins, outs = [], []
    for h in desc.select("h1, h2, h3, h4, h5, h6"):
        label = h.get_text(" ", strip=True)
        pre = h.find_next("pre")
        if pre is None:
            continue
        if SAMPLE_IN.match(label):
            ins.append(pre_text(pre))
        elif SAMPLE_OUT.match(label):
            outs.append(pre_text(pre))

    md = html_to_md(desc)
    md = re.sub(r"~([^~\n]+)~", r"$\1$", md)
    tl = _info(s, ("thời gian", "time limit"))
    ml = _info(s, ("bộ nhớ", "memory"))
    return Fetched("vnoj", code_from_url(url), url, title, md, list(zip(ins, outs)),
                   parse_time_ms(tl) if tl else 1000, parse_memory_mb(ml) if ml else 256)
