"""Clone đề từ VNOJ / Codeforces / AtCoder (HTTP + phân tích HTML, không dùng LLM)."""
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from ..config import USER_AGENT
from . import atcoder, codeforces, vnoj
from .common import Fetched, FetchError

__all__ = ["Fetched", "FetchError", "parse", "fetch", "source_of"]

PARSERS = {"vnoj": vnoj.parse, "codeforces": codeforces.parse, "atcoder": atcoder.parse}


def source_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if host.endswith("vnoi.info"):
        return "vnoj"
    if host.endswith("codeforces.com"):
        return "codeforces"
    if host.endswith("atcoder.jp"):
        return "atcoder"
    raise FetchError(f"Chưa hỗ trợ nguồn này: {host or url}. Hỗ trợ: VNOJ, Codeforces, AtCoder. "
                     "Với nguồn khác, dán đề thủ công (cpj new <slug> --pasted).")


def parse(url: str, html: str) -> Fetched:
    return PARSERS[source_of(url)](url, html)


def _client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=30)


def fetch(url: str) -> Fetched:
    source_of(url)  # báo lỗi sớm nếu nguồn không hỗ trợ
    try:
        with _client() as c:
            r = c.get(url)
    except httpx.HTTPError as e:
        raise FetchError(f"Không tải được {url}: {e}") from e
    if r.status_code in (403, 429, 503):
        raise FetchError(f"Trang {url} bị chặn (HTTP {r.status_code}, có thể do Cloudflare). "
                         "Hãy lưu trang bằng trình duyệt rồi chạy `cpj clone <url> --html <file>`, "
                         "dán đề thủ công, hoặc nhờ Claude WebFetch.")
    if r.status_code == 404:
        raise FetchError(f"Không có bài ở {url} (HTTP 404).")
    if r.status_code != 200:
        raise FetchError(f"Tải {url} lỗi: HTTP {r.status_code}.")
    return parse(url, r.text)
