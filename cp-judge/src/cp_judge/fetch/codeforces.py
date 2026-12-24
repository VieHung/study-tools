"""Codeforces: div.problem-statement, công thức dạng $$$x$$$.

Codeforces thường chặn client tự động bằng Cloudflare (HTTP 403). Khi đó người dùng lưu trang
bằng trình duyệt (Ctrl+S) rồi chạy `cpj clone <url> --html <file>`; parser này dùng cho file đó.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .common import Fetched, FetchError, html_to_md, parse_memory_mb, parse_time_ms, pre_text, soup


def code_from_url(url: str) -> str:
    path = urlparse(url).path
    m = (re.search(r"/problemset/problem/(\d+)/(\w+)", path)
         or re.search(r"/(?:contest|gym)/(\d+)/problem/(\w+)", path))
    if not m:
        raise FetchError(f"Không nhận ra mã bài trong link Codeforces: {url}")
    return m.group(1) + m.group(2)


def _prop(header, cls: str) -> str:
    el = header.select_one(f".{cls}") if header else None
    if el is None:
        return ""
    t = el.select_one(".property-title")
    if t:
        t.extract()
    return el.get_text(" ", strip=True)


def parse(url: str, html: str) -> Fetched:
    s = soup(html)
    st = s.select_one("div.problem-statement")
    if st is None:
        raise FetchError("Không tìm thấy div.problem-statement trên trang Codeforces.")
    header = st.select_one("div.header")
    title_el = header.select_one(".title") if header else None
    title = title_el.get_text(strip=True) if title_el else code_from_url(url)
    tl, ml = _prop(header, "time-limit"), _prop(header, "memory-limit")

    ins = [pre_text(p) for p in st.select("div.sample-test div.input pre")]
    outs = [pre_text(p) for p in st.select("div.sample-test div.output pre")]

    if header:
        header.decompose()
    for sec in st.select(".section-title"):
        sec.name = "h3"
    for p in st.select("div.sample-test pre"):
        p.string = pre_text(p)
    md = html_to_md(st)
    md = re.sub(r"\$\$\$(.+?)\$\$\$", r"$\1$", md, flags=re.S)
    return Fetched("codeforces", code_from_url(url), url, title, md, list(zip(ins, outs)),
                   parse_time_ms(tl) if tl else 1000, parse_memory_mb(ml) if ml else 256)
