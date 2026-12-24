"""Dịch Anh → Việt bằng máy dịch (Google Translate, endpoint công khai), có cache.

Không dùng LLM. Tra Wikipedia để có phần giải thích khái niệm.
"""
from __future__ import annotations

import html
import json
import re
from urllib.parse import quote

import httpx

from .config import USER_AGENT
from .pdftext import clean_text

GT_URL = "https://translate.googleapis.com/translate_a/single"


class TranslateError(Exception):
    pass


def _chunks(text: str, limit: int = 1800) -> list[str]:
    sents = re.split(r"(?<=[.!?;:])\s+", text)
    out, cur = [], ""
    for s in sents:
        while len(s) > limit:
            out.append(s[:limit])
            s = s[limit:]
        if len(cur) + len(s) + 1 > limit and cur:
            out.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def google_translate(text: str, src: str = "en", dst: str = "vi") -> str:
    parts = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=20.0) as c:
        for chunk in _chunks(text, 1200):
            try:
                r = c.get(GT_URL, params={"client": "gtx", "sl": src, "tl": dst, "dt": "t", "q": chunk})
                r.raise_for_status()
                data = r.json()
            except (httpx.HTTPError, ValueError) as e:
                raise TranslateError(f"Google Translate: {e.__class__.__name__}") from e
            parts.append("".join(seg[0] for seg in data[0] if seg and seg[0]))
    return " ".join(parts).strip()


def mymemory_translate(text: str, src: str = "en", dst: str = "vi") -> str:
    """MyMemory: API dịch công khai miễn phí (giới hạn ~5000 ký tự/ngày khi ẩn danh)."""
    parts = []
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=20.0) as c:
        for chunk in _chunks(text, 480):
            try:
                r = c.get("https://api.mymemory.translated.net/get",
                          params={"q": chunk, "langpair": f"{src}|{dst}"})
                r.raise_for_status()
                data = r.json()
            except (httpx.HTTPError, ValueError) as e:
                raise TranslateError(f"MyMemory: {e.__class__.__name__}") from e
            if data.get("quotaFinished") or int(data.get("responseStatus") or 200) != 200:
                raise TranslateError(f"MyMemory: {data.get('responseDetails') or 'hết hạn mức'}")
            parts.append(html.unescape(data["responseData"]["translatedText"]))
    return " ".join(parts).strip()


ENGINES = {"google": google_translate, "mymemory": mymemory_translate}


def translate(text: str, db=None, engine: str = "google") -> str:
    """Dịch có cache; nếu máy dịch chính lỗi thì thử máy dịch còn lại."""
    text = clean_text(text)
    if not text:
        return ""
    if engine == "off":
        raise TranslateError("Máy dịch đang tắt (xem Cài đặt).")
    if db is not None:
        hit = db.cached_translation(text)
        if hit is not None:
            return hit
    order = [engine] + [e for e in ENGINES if e != engine]
    errors = []
    out = ""
    for name in order:
        fn = ENGINES.get(name)
        if not fn:
            continue
        try:
            out = fn(text)
            break
        except TranslateError as e:
            errors.append(str(e))
    if not out:
        raise TranslateError("Không dịch được — " + "; ".join(errors))
    if db is not None:
        db.cache_translation(text, out)
    return out


# ---------------------------------------------------------------------------
WIKI_CONTEXT = "machine learning OR computer science OR algorithm OR neural network"


def _wiki_exact(c: httpx.Client, term: str) -> str | None:
    """Trang có tên đúng bằng thuật ngữ (theo redirect, vd SMTP → Simple Mail Transfer Protocol)."""
    try:
        r = c.get("https://en.wikipedia.org/w/api.php", params={
            "action": "query", "titles": term, "redirects": 1, "prop": "pageprops",
            "format": "json"})
        r.raise_for_status()
        pages = r.json().get("query", {}).get("pages", {})
    except (httpx.HTTPError, ValueError):
        return None
    for p in pages.values():
        if "missing" in p or "invalid" in p or "disambiguation" in (p.get("pageprops") or {}):
            return None
        return p.get("title")
    return None


def wikipedia_summary(term: str, db=None) -> dict | None:
    """Tìm bài Wikipedia phù hợp ngữ cảnh IT/AI (có cache). Trả về {title, extract, url, lang}."""
    key = "wiki:" + term.strip().lower()
    if db is not None:
        hit = db.cached_translation(key)
        if hit is not None:
            try:
                return json.loads(hit)
            except ValueError:
                pass
    out = _wikipedia_summary(term)
    if db is not None and out is not _RATE_LIMITED:
        db.cache_translation(key, json.dumps(out, ensure_ascii=False))
    return None if out is _RATE_LIMITED else out


_RATE_LIMITED = object()


def _wikipedia_summary(term: str):
    with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=15.0, follow_redirects=True) as c:
        tl = term.lower()
        snippet_hit = None

        def search(q: str) -> tuple[str | None, int]:
            nonlocal snippet_hit
            r = c.get("https://en.wikipedia.org/w/api.php", params={
                "action": "query", "list": "search", "srsearch": q, "srlimit": 5, "format": "json"})
            r.raise_for_status()
            best, rank = None, 9
            for h in r.json().get("query", {}).get("search", []):
                ht = h["title"].lower()
                # đúng tên > "tên (lĩnh vực)" > tên chứa thuật ngữ
                rk = 0 if ht == tl else 1 if ht.startswith(tl + " (") else 2 if (tl in ht or ht in tl) else 9
                if rk < rank:
                    best, rank = h["title"], rk
                if snippet_hit is None and tl in re.sub(r"<[^>]+>", "", h.get("snippet", "")).lower():
                    snippet_hit = h["title"]
            return best, rank

        try:
            # 1) bài tên "<term>" / "<term> (lĩnh vực)" trong ngữ cảnh IT/AI (Transformer → Transformer (ML))
            # 2) trang đúng tên / redirect (SMTP → Simple Mail Transfer Protocol)
            # 3) bài có tên chứa thuật ngữ, 4) tìm trơn
            title, rank = search(f'"{term}" {WIKI_CONTEXT}')
            if rank > 1:
                title = _wiki_exact(c, term) or title or search(term)[0]
        except httpx.HTTPStatusError as e:
            return _RATE_LIMITED if e.response.status_code == 429 else None
        except (httpx.HTTPError, ValueError):
            return _RATE_LIMITED  # lỗi mạng: không cache
        # chỉ nhắc tới trong đoạn trích (không phải tên bài) → dễ lạc đề, chỉ dùng cho cụm nhiều từ
        if not title and snippet_hit and len(term.split()) >= 2:
            title = snippet_hit
        if not title:
            return None
        # Ưu tiên bản tiếng Việt nếu có
        try:
            r = c.get("https://en.wikipedia.org/w/api.php", params={
                "action": "query", "titles": title, "prop": "langlinks", "lllang": "vi",
                "format": "json"})
            pages = r.json().get("query", {}).get("pages", {})
            vi_title = None
            for p in pages.values():
                for ll in p.get("langlinks", []) or []:
                    vi_title = ll.get("*")
            if vi_title:
                s = c.get(f"https://vi.wikipedia.org/api/rest_v1/page/summary/{quote(vi_title)}")
                if s.status_code == 200 and s.json().get("extract"):
                    j = s.json()
                    return {"title": j.get("title", vi_title), "extract": j["extract"],
                            "url": j.get("content_urls", {}).get("desktop", {}).get("page", ""),
                            "lang": "vi"}
            s = c.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote(title)}")
            if s.status_code == 200:
                j = s.json()
                if j.get("type") == "disambiguation":
                    return None
                return {"title": j.get("title", title), "extract": j.get("extract", ""),
                        "url": j.get("content_urls", {}).get("desktop", {}).get("page", ""),
                        "lang": "en"}
        except (httpx.HTTPError, ValueError):
            pass
    return _RATE_LIMITED  # lỗi tạm thời: không cache, lần sau tra lại
