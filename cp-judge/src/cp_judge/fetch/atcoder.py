"""AtCoder (atcoder.jp): lấy bản tiếng Anh (span.lang-en), <var>x</var> → $x$."""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .common import Fetched, FetchError, html_to_md, parse_memory_mb, parse_time_ms, pre_text, soup


def code_from_url(url: str) -> str:
    m = re.search(r"/tasks/([^/?#]+)", urlparse(url).path)
    if not m:
        raise FetchError(f"Không nhận ra mã bài trong link AtCoder: {url}")
    return m.group(1)


def parse(url: str, html: str) -> Fetched:
    s = soup(html)
    ts = s.select_one("#task-statement")
    if ts is None:
        raise FetchError("Không tìm thấy #task-statement trên trang AtCoder.")
    body = ts.select_one("span.lang-en") or ts.select_one("span.lang-ja") or ts

    ins, outs = [], []
    for h in body.select("h3"):
        label = h.get_text(" ", strip=True)
        pre = h.find_next("pre")
        if pre is None:
            continue
        if re.match(r"^(Sample Input|入力例)", label):
            ins.append(pre_text(pre))
        elif re.match(r"^(Sample Output|出力例)", label):
            outs.append(pre_text(pre))

    for v in body.select("var"):
        v.replace_with(f"${v.get_text()}$")
    for junk in body.select("script, style, .btn-copy, .div-btn-copy"):
        junk.decompose()
    md = html_to_md(body)

    title_el = s.select_one("span.h2")
    title = ""
    if title_el:
        title = next((t.strip() for t in title_el.find_all(string=True, recursive=False) if t.strip()),
                     title_el.get_text(" ", strip=True))
    limits = s.find(string=re.compile(r"Time Limit"))
    tl = ml = None
    if limits:
        m = re.search(r"Time Limit:\s*([^/]+)/\s*Memory Limit:\s*(.+)", " ".join(limits.split()))
        if m:
            tl, ml = m.group(1), m.group(2)
    return Fetched("atcoder", code_from_url(url), url, title or code_from_url(url), md,
                   list(zip(ins, outs)), parse_time_ms(tl) if tl else 2000,
                   parse_memory_mb(ml) if ml else 1024)
