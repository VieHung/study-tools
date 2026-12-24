"""Tìm metadata và tải bản PDF công khai của bài báo.

Nguồn (không cần API key): arXiv API, OpenAlex (bao gồm dữ liệu Unpaywall),
Semantic Scholar, Crossref, thẻ <meta name="citation_pdf_url"> của trang web.
"""
from __future__ import annotations

import difflib
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urljoin

import httpx

from .config import USER_AGENT

Progress = Callable[[str], None]

ARXIV_NEW = r"\d{4}\.\d{4,5}"
ARXIV_OLD = r"[a-z\-]+(?:\.[A-Z]{2})?/\d{7}"
ARXIV_ID_RE = re.compile(rf"(?<![\w.])({ARXIV_NEW}|{ARXIV_OLD})(v\d+)?(?![\w])")
ARXIV_URL_RE = re.compile(rf"arxiv\.org/(?:abs|pdf|html)/({ARXIV_NEW}|{ARXIV_OLD})(v\d+)?", re.I)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"<>]+)", re.I)


class FetchError(Exception):
    pass


@dataclass
class PaperMeta:
    title: str = ""
    authors: list[str] = field(default_factory=list)
    year: int | None = None
    venue: str = ""
    doi: str = ""
    arxiv_id: str = ""
    abstract: str = ""
    url: str = ""
    pdf_urls: list[str] = field(default_factory=list)
    source: str = ""
    score: float = 0.0

    def add_pdf(self, url: str | None) -> None:
        if url and url not in self.pdf_urls:
            self.pdf_urls.append(url)

    def merge(self, other: "PaperMeta") -> None:
        for k in ("title", "venue", "doi", "arxiv_id", "abstract", "url"):
            if not getattr(self, k) and getattr(other, k):
                setattr(self, k, getattr(other, k))
        if not self.authors:
            self.authors = other.authors
        if not self.year:
            self.year = other.year
        for u in other.pdf_urls:
            self.add_pdf(u)

    @property
    def authors_str(self) -> str:
        return ", ".join(self.authors)

    def label(self) -> str:
        bits = [self.title or "(không có tiêu đề)"]
        meta = " · ".join(x for x in [
            (self.authors[0] + (" et al." if len(self.authors) > 1 else "")) if self.authors else "",
            str(self.year or ""), self.venue] if x)
        if meta:
            bits.append(meta)
        return "\n".join(bits)


# ---------------------------------------------------------------------------
def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=httpx.Timeout(25.0, connect=10.0),
                        follow_redirects=True)


def norm_title(t: str) -> str:
    t = html.unescape(t or "").lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return " ".join(t.split())


def title_sim(a: str, b: str) -> float:
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def clean_doi(doi: str) -> str:
    doi = doi.strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.I)
    doi = re.sub(r"^doi:\s*", "", doi, flags=re.I)
    return doi.rstrip(".,;)]}")


def classify_query(q: str) -> tuple[str, str]:
    """Trả về (loại, giá trị): arxiv | doi | url | title."""
    q = q.strip()
    m = ARXIV_URL_RE.search(q)
    if m:
        return "arxiv", m.group(1)
    m = re.match(r"^\s*arxiv:\s*(\S+)", q, re.I)
    if m and ARXIV_ID_RE.fullmatch(m.group(1)):
        return "arxiv", ARXIV_ID_RE.fullmatch(m.group(1)).group(1)
    if ARXIV_ID_RE.fullmatch(q):
        return "arxiv", ARXIV_ID_RE.fullmatch(q).group(1)
    m = DOI_RE.search(q)
    if m and (q.lower().startswith(("10.", "doi", "https://doi.org", "http://doi.org", "https://dx.doi.org"))):
        doi = clean_doi(m.group(1))
        am = re.match(r"10\.48550/arxiv\.(.+)", doi, re.I)
        if am:
            return "arxiv", am.group(1)
        return "doi", doi
    if re.match(r"^https?://", q, re.I):
        return "url", q
    return "title", q


# ---------------------------------------------------------------------------
# arXiv
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"


def _arxiv_entries(c: httpx.Client, params: dict) -> list[PaperMeta]:
    r = c.get("https://export.arxiv.org/api/query", params=params)
    r.raise_for_status()
    root = ET.fromstring(r.text)
    out = []
    for e in root.findall(f"{ATOM}entry"):
        id_url = (e.findtext(f"{ATOM}id") or "").strip()
        m = ARXIV_URL_RE.search(id_url)
        if not m:
            continue
        aid = m.group(1)
        title = " ".join((e.findtext(f"{ATOM}title") or "").split())
        if not title or title.lower() == "error":
            continue
        meta = PaperMeta(
            title=title,
            authors=[" ".join((a.findtext(f"{ATOM}name") or "").split()) for a in e.findall(f"{ATOM}author")],
            year=int((e.findtext(f"{ATOM}published") or "0")[:4] or 0) or None,
            venue=(e.findtext(f"{ARXIV_NS}journal_ref") or "arXiv").strip(),
            doi=(e.findtext(f"{ARXIV_NS}doi") or "").strip(),
            arxiv_id=aid,
            abstract=" ".join((e.findtext(f"{ATOM}summary") or "").split()),
            url=f"https://arxiv.org/abs/{aid}",
            source="arXiv",
        )
        meta.add_pdf(f"https://arxiv.org/pdf/{aid}")
        out.append(meta)
    return out


def arxiv_by_id(c: httpx.Client, aid: str) -> PaperMeta | None:
    res = _arxiv_entries(c, {"id_list": aid, "max_results": 1})
    return res[0] if res else None


def arxiv_search_title(c: httpx.Client, title: str, n: int = 5) -> list[PaperMeta]:
    words = [w for w in norm_title(title).split() if len(w) > 2][:12]
    if not words:
        return []
    q = " AND ".join(f"ti:{w}" for w in words)
    return _arxiv_entries(c, {"search_query": q, "max_results": n})


# ---------------------------------------------------------------------------
# OpenAlex
def _openalex_meta(w: dict) -> PaperMeta:
    meta = PaperMeta(
        title=" ".join((w.get("display_name") or w.get("title") or "").split()),
        authors=[a.get("author", {}).get("display_name", "") for a in w.get("authorships") or []],
        year=w.get("publication_year"),
        doi=clean_doi(w.get("doi") or ""),
        url=(w.get("primary_location") or {}).get("landing_page_url") or w.get("id", ""),
        source="OpenAlex",
    )
    src = ((w.get("primary_location") or {}).get("source") or {})
    meta.venue = src.get("display_name") or ""
    inv = w.get("abstract_inverted_index")
    if inv:
        pos = sorted((p, word) for word, ps in inv.items() for p in ps)
        meta.abstract = " ".join(word for _, word in pos)
    best = w.get("best_oa_location") or {}
    meta.add_pdf(best.get("pdf_url"))
    for loc in w.get("locations") or []:
        meta.add_pdf(loc.get("pdf_url"))
        land = loc.get("landing_page_url") or ""
        m = ARXIV_URL_RE.search(land)
        if m and not meta.arxiv_id:
            meta.arxiv_id = m.group(1)
    m = re.match(r"10\.48550/arxiv\.(.+)", meta.doi, re.I)
    if m and not meta.arxiv_id:
        meta.arxiv_id = m.group(1)
    if meta.arxiv_id:
        meta.add_pdf(f"https://arxiv.org/pdf/{meta.arxiv_id}")
    return meta


def openalex_by_doi(c: httpx.Client, doi: str) -> PaperMeta | None:
    r = c.get(f"https://api.openalex.org/works/doi:{quote(doi, safe='/')}")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return _openalex_meta(r.json())


def openalex_search(c: httpx.Client, query: str, n: int = 6) -> list[PaperMeta]:
    r = c.get("https://api.openalex.org/works", params={"search": query[:300], "per-page": n})
    r.raise_for_status()
    return [_openalex_meta(w) for w in r.json().get("results", [])]


# ---------------------------------------------------------------------------
# Semantic Scholar (giới hạn tốc độ khi không có key -> chỉ dùng làm nguồn phụ)
S2_FIELDS = "title,authors,year,venue,externalIds,openAccessPdf,abstract,url"


def _s2_meta(p: dict) -> PaperMeta:
    ext = p.get("externalIds") or {}
    meta = PaperMeta(
        title=p.get("title") or "",
        authors=[a.get("name", "") for a in p.get("authors") or []],
        year=p.get("year"),
        venue=p.get("venue") or "",
        doi=ext.get("DOI") or "",
        arxiv_id=ext.get("ArXiv") or "",
        abstract=p.get("abstract") or "",
        url=p.get("url") or "",
        source="Semantic Scholar",
    )
    meta.add_pdf((p.get("openAccessPdf") or {}).get("url"))
    if meta.arxiv_id:
        meta.add_pdf(f"https://arxiv.org/pdf/{meta.arxiv_id}")
    return meta


def s2_lookup(c: httpx.Client, key: str) -> PaperMeta | None:
    try:
        r = c.get(f"https://api.semanticscholar.org/graph/v1/paper/{quote(key, safe=':/')}",
                  params={"fields": S2_FIELDS})
        if r.status_code != 200:
            return None
        return _s2_meta(r.json())
    except httpx.HTTPError:
        return None


def s2_match_title(c: httpx.Client, title: str) -> PaperMeta | None:
    try:
        r = c.get("https://api.semanticscholar.org/graph/v1/paper/search/match",
                  params={"query": title[:300], "fields": S2_FIELDS})
        if r.status_code != 200:
            return None
        data = r.json().get("data") or []
        return _s2_meta(data[0]) if data else None
    except httpx.HTTPError:
        return None


# ---------------------------------------------------------------------------
# Crossref (khớp chuỗi trích dẫn tự do)
def crossref_bibliographic(c: httpx.Client, ref: str, n: int = 3) -> list[PaperMeta]:
    r = c.get("https://api.crossref.org/works",
              params={"query.bibliographic": ref[:500], "rows": n,
                      "select": "DOI,title,author,issued,container-title,score"})
    r.raise_for_status()
    out = []
    for it in r.json().get("message", {}).get("items", []):
        year = None
        try:
            year = it["issued"]["date-parts"][0][0]
        except (KeyError, IndexError, TypeError):
            pass
        out.append(PaperMeta(
            title=" ".join((it.get("title") or [""])[0].split()),
            authors=[" ".join(x for x in (a.get("given"), a.get("family")) if x)
                     for a in it.get("author") or []],
            year=year, venue=(it.get("container-title") or [""])[0],
            doi=it.get("DOI", ""), source="Crossref", score=float(it.get("score") or 0)))
    return out


# ---------------------------------------------------------------------------
# Trang web bất kỳ: tìm <meta name="citation_pdf_url">
def scrape_landing(c: httpx.Client, url: str) -> PaperMeta:
    meta = PaperMeta(url=url, source="web")
    r = c.get(url)
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype or r.content[:4] == b"%PDF":
        meta.add_pdf(str(r.url))
        return meta
    text = r.text

    def tag(name: str) -> list[str]:
        pat = re.compile(
            rf'<meta[^>]+(?:name|property)=["\']{name}["\'][^>]*content=["\']([^"\']+)["\']'
            rf'|<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:name|property)=["\']{name}["\']', re.I)
        return [html.unescape(a or b) for a, b in pat.findall(text)]

    for u in tag("citation_pdf_url"):
        meta.add_pdf(urljoin(str(r.url), u))
    meta.title = (tag("citation_title") or tag("og:title") or [""])[0]
    meta.authors = tag("citation_author")
    dois = tag("citation_doi")
    if dois:
        meta.doi = clean_doi(dois[0])
    dates = tag("citation_publication_date") or tag("citation_date")
    if dates and re.match(r"\d{4}", dates[0]):
        meta.year = int(dates[0][:4])
    meta.venue = (tag("citation_journal_title") or tag("citation_conference_title") or [""])[0]
    # OpenReview / ACL Anthology quy ước
    m = re.search(r"openreview\.net/forum\?id=([\w\-]+)", url)
    if m:
        meta.add_pdf(f"https://openreview.net/pdf?id={m.group(1)}")
    if "aclanthology.org" in url and not url.endswith(".pdf"):
        meta.add_pdf(url.rstrip("/") + ".pdf")
    return meta


# ---------------------------------------------------------------------------
def resolve(query: str, progress: Progress = lambda s: None) -> list[PaperMeta]:
    """Trả về danh sách ứng viên (đã sắp xếp, phần tử đầu là khớp nhất)."""
    kind, val = classify_query(query)
    with client() as c:
        if kind == "arxiv":
            progress(f"Đang tra arXiv: {val}")
            try:
                m = arxiv_by_id(c, val)
            except httpx.HTTPError:
                # API arXiv hay trả 429 khi tra dồn dập — vẫn tải thẳng PDF được
                progress("API arXiv đang bận, tra qua Semantic Scholar…")
                m = s2_lookup(c, f"ARXIV:{val}") or PaperMeta(source="arXiv")
                m.arxiv_id = val
                m.url = m.url or f"https://arxiv.org/abs/{val}"
                m.add_pdf(f"https://arxiv.org/pdf/{val}")
            if not m:
                raise FetchError(f"Không tìm thấy arXiv:{val}")
            return [m]
        if kind == "doi":
            progress(f"Đang tra DOI: {val}")
            m = None
            try:
                m = openalex_by_doi(c, val)
            except httpx.HTTPError:
                pass
            s2 = s2_lookup(c, f"DOI:{val}")
            if m and s2:
                m.merge(s2)
            m = m or s2
            if not m:
                m = PaperMeta(doi=val, url=f"https://doi.org/{val}", source="DOI")
            if not m.arxiv_id and m.title:
                _attach_arxiv_by_title(c, m, progress)
            if not m.pdf_urls:
                try:
                    progress("Đang đọc trang của nhà xuất bản…")
                    m.merge(scrape_landing(c, f"https://doi.org/{val}"))
                except httpx.HTTPError:
                    pass
            return [m]
        if kind == "url":
            progress("Đang đọc trang web…")
            m = scrape_landing(c, val)
            if m.doi:
                try:
                    oa = openalex_by_doi(c, m.doi)
                    if oa:
                        m.merge(oa)
                except httpx.HTTPError:
                    pass
            if m.title and not m.arxiv_id and not m.pdf_urls:
                _attach_arxiv_by_title(c, m, progress)
            if not m.title and not m.pdf_urls:
                raise FetchError("Trang này không có thông tin bài báo hoặc link PDF.")
            return [m]
        # title search
        progress("Đang tìm theo tiêu đề (OpenAlex, arXiv)…")
        cands: list[PaperMeta] = []
        try:
            cands += openalex_search(c, val)
        except httpx.HTTPError:
            pass
        try:
            cands += arxiv_search_title(c, val)
        except (httpx.HTTPError, ET.ParseError):
            pass
        if not cands:
            s2 = s2_match_title(c, val)
            if s2:
                cands.append(s2)
        if not cands:
            raise FetchError("Không tìm thấy bài báo nào khớp.")
        return _dedupe_rank(cands, val)


def _dedupe_rank(cands: list[PaperMeta], title: str) -> list[PaperMeta]:
    groups: list[PaperMeta] = []
    for m in cands:
        m.score = title_sim(m.title, title)
        for g in groups:
            if (m.doi and g.doi and m.doi.lower() == g.doi.lower()) or \
               (m.arxiv_id and m.arxiv_id == g.arxiv_id) or title_sim(m.title, g.title) > 0.93:
                g.merge(m)
                g.score = max(g.score, m.score)
                break
        else:
            groups.append(m)
    groups.sort(key=lambda g: (-g.score, -(g.year or 0)))
    return groups


def _attach_arxiv_by_title(c: httpx.Client, m: PaperMeta, progress: Progress) -> None:
    progress("Đang tìm bản arXiv…")
    try:
        for a in arxiv_search_title(c, m.title, 3):
            if title_sim(a.title, m.title) > 0.9:
                m.arxiv_id = a.arxiv_id
                m.add_pdf(f"https://arxiv.org/pdf/{a.arxiv_id}")
                if not m.abstract:
                    m.abstract = a.abstract
                return
    except (httpx.HTTPError, ET.ParseError):
        pass


def complete_for_download(m: PaperMeta, progress: Progress = lambda s: None) -> PaperMeta:
    """Bổ sung link PDF cho ứng viên được chọn (khi tìm theo tiêu đề)."""
    with client() as c:
        if m.doi and not m.pdf_urls:
            try:
                oa = openalex_by_doi(c, m.doi)
                if oa:
                    m.merge(oa)
            except httpx.HTTPError:
                pass
        if not m.arxiv_id and m.title:
            _attach_arxiv_by_title(c, m, progress)
        if not m.pdf_urls and m.title:
            s2 = s2_match_title(c, m.title)
            if s2 and title_sim(s2.title, m.title) > 0.9:
                m.merge(s2)
    return m


def resolve_reference(ref: str, progress: Progress = lambda s: None) -> PaperMeta | None:
    """Tìm bài báo tương ứng với một mục trong danh sách tài liệu tham khảo."""
    m = ARXIV_ID_RE.search(ref) if re.search(r"arxiv", ref, re.I) else None
    with client() as c:
        if m:
            progress(f"Tìm thấy arXiv:{m.group(1)} trong trích dẫn")
            try:
                a = arxiv_by_id(c, m.group(1))
                if a:
                    return a
            except (httpx.HTTPError, ET.ParseError):
                pass
        d = DOI_RE.search(ref)
        if d:
            doi = clean_doi(d.group(1))
            progress(f"Tìm thấy DOI {doi} trong trích dẫn")
            try:
                o = openalex_by_doi(c, doi)
                if o:
                    if not o.arxiv_id:
                        _attach_arxiv_by_title(c, o, progress)
                    return o
            except httpx.HTTPError:
                pass
        title = guess_title_from_reference(ref)
        progress(f"Đang tìm: “{title[:80]}”")
        cands: list[PaperMeta] = []
        for fn in (lambda: openalex_search(c, title, 5), lambda: arxiv_search_title(c, title, 3)):
            try:
                cands += fn()
            except (httpx.HTTPError, ET.ParseError):
                pass
        best = _dedupe_rank(cands, title)[0] if cands else None
        if best and best.score >= 0.8:
            if not best.arxiv_id:
                _attach_arxiv_by_title(c, best, progress)
            return best
        progress("Đang khớp trích dẫn qua Crossref…")
        try:
            cr = crossref_bibliographic(c, ref)
        except httpx.HTTPError:
            cr = []
        for x in cr:
            if title_sim(x.title, title) > 0.75 or (x.title and norm_title(x.title) in norm_title(ref)):
                try:
                    o = openalex_by_doi(c, x.doi) if x.doi else None
                except httpx.HTTPError:
                    o = None
                if o:
                    x.merge(o)
                if not x.arxiv_id:
                    _attach_arxiv_by_title(c, x, progress)
                return x
        return best if best and best.score >= 0.65 else None


def guess_title_from_reference(ref: str) -> str:
    """Heuristic: tiêu đề thường là câu sau phần tác giả/năm, hoặc nằm trong ngoặc kép."""
    ref = " ".join(ref.split())
    ref = re.sub(r"^\[?\d+\]?\.?\s*", "", ref)
    q = re.search(r"[“\"]([^”\"]{15,})[”\"]", ref)
    if q:
        return q.group(1).strip(" ,.")
    # APA: "Hu, E. J., ... (2021). Title. Venue"
    m = re.search(r"\(\d{4}[a-z]?\)\.?\s*(.+?)\.\s", ref)
    if m and len(m.group(1)) > 15:
        return m.group(1)
    # ACL/natbib: "Authors. 2021. Title. Venue"
    m = re.search(r"(?:^|[.,]\s)(?:19|20)\d{2}[a-z]?\.\s+(.+?)(?<![A-Z])\.\s", ref + " ")
    if m and len(m.group(1)) > 15:
        return m.group(1)
    # "Authors. Title. Venue, year." -> chọn đoạn dài nhất trong 3 đoạn đầu, bỏ đoạn giống danh sách tên
    parts = [p.strip() for p in re.split(r"(?<=[a-z0-9\)\]?!])\.\s+(?=[A-Z0-9“\"])", ref) if p.strip()]
    venue = re.compile(r"^(In |Proc|Advances in|arXiv|CoRR|Journal|Trans)|\b(Conference|Proceedings|"
                       r"Workshop|Symposium|pages|vol\.|Volume|PMLR|IEEE|ACM|Springer|Press|"
                       r"preprint|URL|https?://|doi)\b", re.I)
    scored = []
    for i, p in enumerate(parts[:5]):
        namey = len(re.findall(r"\b[A-Z]\.", p)) + p.count(" and ") * 2 + p.count(",")
        words = len(p.split())
        s = words - 1.5 * namey - (3 if i == 0 else 0) + (2 if i == 1 else 0)
        if venue.search(p):
            s -= 8
        if re.fullmatch(r"(19|20)\d{2}[a-z]?", p.strip(" ."), re.I):
            s -= 10
        scored.append((s, p))
    if scored:
        return max(scored)[1]
    return ref[:200]


# ---------------------------------------------------------------------------
def slugify(m: PaperMeta) -> str:
    first = (m.authors[0].split()[-1] if m.authors else "paper")
    words = [w for w in norm_title(m.title).split() if len(w) > 3][:4]
    s = "-".join([first.lower(), str(m.year or "")] + words)
    s = re.sub(r"[^a-z0-9\-]+", "", s.lower()).strip("-")
    return s[:80] or "paper"


def download_pdf(m: PaperMeta, dest_dir: Path, progress: Progress = lambda s: None) -> Path:
    if not m.pdf_urls:
        raise FetchError("Không có bản PDF công khai nào được biết cho bài này.")
    dest_dir.mkdir(parents=True, exist_ok=True)
    base = slugify(m)
    target = dest_dir / f"{base}.pdf"
    i = 2
    while target.exists():
        target = dest_dir / f"{base}-{i}.pdf"
        i += 1
    errors = []
    with client() as c:
        for url in m.pdf_urls:
            progress(f"Đang tải: {url}")
            try:
                with c.stream("GET", url, timeout=httpx.Timeout(90.0, connect=15.0)) as r:
                    if r.status_code != 200:
                        errors.append(f"{url}: HTTP {r.status_code}")
                        continue
                    it = r.iter_bytes()
                    head = b""
                    for chunk in it:
                        head += chunk
                        if len(head) >= 1024:
                            break
                    if b"%PDF" not in head[:1024]:
                        errors.append(f"{url}: không phải PDF")
                        continue
                    with open(target, "wb") as f:
                        f.write(head)
                        for chunk in it:
                            f.write(chunk)
                return target
            except httpx.HTTPError as e:
                errors.append(f"{url}: {e.__class__.__name__}")
    raise FetchError("Không tải được PDF:\n" + "\n".join(errors))
