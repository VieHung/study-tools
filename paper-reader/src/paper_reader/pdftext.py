"""Phân tích văn bản PDF (không dùng LLM).

- Tách danh sách tài liệu tham khảo (kiểu số [n] và kiểu tác giả-năm).
- Xác định trích dẫn gần một cụm từ được chọn (qua hyperlink nội bộ, [n], (Tác giả, năm)).
- Tìm đoạn định nghĩa thuật ngữ trong một bài báo (chấm điểm theo mẫu câu định nghĩa).
- Tìm dạng đầy đủ của từ viết tắt (thuật toán Schwartz–Hearst).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pymupdf as fitz

REF_HEAD_RE = re.compile(
    r"^\s*(?:[0-9IVX]+\.?\s*)?(References|REFERENCES|Bibliography|BIBLIOGRAPHY|"
    r"Literature Cited|Works Cited|R\s?E\s?F\s?E\s?R\s?E\s?N\s?C\s?E\s?S)\s*$")
STOP_HEAD_RE = re.compile(
    r"^\s*(Appendix|APPENDIX|Appendices|Supplementary|SUPPLEMENTARY|NeurIPS Paper Checklist|"
    r"Checklist|[A-H](?:\.\d+)?\s{1,4}[A-Z][A-Za-z\-]+(?:\s+[A-Za-z\-]+){0,7})\s*$")
NUM_CITE_RE = re.compile(r"\[(\d{1,3}(?:\s*[\-–,]\s*\d{1,3})*)\]")
AY_CITE_RE = re.compile(
    r"([A-Z][A-Za-zÀ-ÿ'\-]+)(?:\s+et\s+al\.?|\s+(?:and|&)\s+[A-Z][A-Za-zÀ-ÿ'\-]+)?,?\s*\(?((?:19|20)\d{2})[a-z]?")
YEAR_RE = re.compile(r"\b((?:19|20)\d{2})[a-z]?\b")

DEF_CUES = [
    (r"\bwe (?:propose|introduce|present|call|term|dub|name|define)\b", 4.0),
    (r"\b(?:is|are) (?:defined as|referred to as|called|known as)\b", 4.0),
    (r"\brefers? to\b", 3.5),
    (r"\b(?:called|named|dubbed|termed|denoted)\b", 2.5),
    (r"\b(?:is|are) an? \b", 2.0),
    (r"\bwhich (?:is|are|consists|uses|learns)\b", 1.5),
    (r"\b(?:consists? of|is based on|in which|that (?:is|are))\b", 1.0),
    (r"\b(?:our|the proposed) (?:method|approach|model|framework)\b", 1.0),
]


def clean_text(s: str) -> str:
    s = s.replace("­", "")
    s = re.sub(r"(\w)-\n(\w)", r"\1\2", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff").replace("ﬃ", "ffi")
    return re.sub(r"[ \t]+", " ", s).strip()


@dataclass
class RefEntry:
    index: int
    key: str  # số trong [n] nếu có
    text: str
    page: int
    bbox: tuple
    year: str = ""

    def short(self, n: int = 160) -> str:
        return self.text if len(self.text) <= n else self.text[: n - 1] + "…"


@dataclass
class CitationHit:
    method: str  # link | numeric | author-year
    marker: str
    refs: list[RefEntry] = field(default_factory=list)
    page: int = -1  # trang chứa trích dẫn được dùng


# ---------------------------------------------------------------------------
def _lines(page: fitz.Page) -> list[dict]:
    out = []
    d = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP)
    for bi, b in enumerate(d.get("blocks", [])):
        if b.get("type") != 0:
            continue
        for line in b.get("lines", []):
            spans = line.get("spans", [])
            text = "".join(s.get("text", "") for s in spans)
            if not text.strip():
                continue
            bold = any((s.get("flags", 0) & 16) or "Bold" in s.get("font", "") for s in spans)
            size = max((s.get("size", 0) for s in spans), default=0)
            out.append({"text": text, "bbox": tuple(line["bbox"]), "block": bi,
                        "bold": bold, "size": size})
    return out


def find_reference_section(doc: fitz.Document) -> tuple[int, float] | None:
    """(trang, y) của tiêu đề References. Ưu tiên lần xuất hiện ở nửa sau tài liệu."""
    hits = []
    for pno in range(doc.page_count):
        for ln in _lines(doc[pno]):
            if REF_HEAD_RE.match(ln["text"]):
                hits.append((pno, ln["bbox"][3]))
    if not hits:
        return None
    later = [h for h in hits if h[0] >= doc.page_count * 0.3]
    return (later or hits)[0]


def extract_references(doc: fitz.Document) -> list[RefEntry]:
    start = find_reference_section(doc)
    if not start:
        return []
    spno, sy = start
    lines: list[dict] = []
    stop = False
    for pno in range(spno, doc.page_count):
        page = doc[pno]
        pw = page.rect.width
        plines = _lines(page)
        if pno == spno:
            # chỉ lấy phần sau tiêu đề (cùng cột hoặc cột sau)
            head_x = next((l["bbox"][0] for l in plines if REF_HEAD_RE.match(l["text"])), 0)
            head_col = 0 if head_x < pw / 2 else 1
            plines = [l for l in plines
                      if ((0 if l["bbox"][0] < pw / 2 else 1) > head_col)
                      or ((0 if l["bbox"][0] < pw / 2 else 1) == head_col and l["bbox"][1] >= sy - 1)]
            plines = [l for l in plines if not REF_HEAD_RE.match(l["text"])]
        for l in plines:
            t = l["text"].strip()
            if STOP_HEAD_RE.match(t) and (l["bold"] or t.lower().startswith(("appendix", "supplementary"))) \
                    and "," not in t:
                stop = True
                break
            # bỏ số trang / header lặp
            if re.fullmatch(r"\d{1,4}", t):
                continue
            l["page"] = pno
            l["col"] = 0 if l["bbox"][0] < pw / 2 - 10 else 1
            lines.append(l)
        if stop:
            break
    if not lines:
        return []

    entries: list[dict] = []
    numbered = sum(1 for l in lines if re.match(r"^\s*\[\d{1,3}\]", l["text"]))
    dotted = sum(1 for l in lines if re.match(r"^\s*\d{1,3}\.\s+\S", l["text"]))
    if numbered >= 3:
        pat = re.compile(r"^\s*\[(\d{1,3})\]")
    elif dotted >= 5:
        pat = re.compile(r"^\s*(\d{1,3})\.\s+")
    else:
        pat = None

    if pat:
        for l in lines:
            m = pat.match(l["text"])
            if m:
                entries.append({"key": m.group(1), "lines": [l]})
            elif entries:
                entries[-1]["lines"].append(l)
    else:
        # kiểu tác giả-năm: dựa vào thụt lề treo (hanging indent) hoặc khoảng cách dòng
        col_left: dict[tuple, float] = {}
        for l in lines:
            k = (l["page"], l["col"])
            col_left[k] = min(col_left.get(k, 1e9), l["bbox"][0])
        heights = sorted(l["bbox"][3] - l["bbox"][1] for l in lines)
        lh = heights[len(heights) // 2] if heights else 10
        prev = None
        for l in lines:
            left = col_left[(l["page"], l["col"])]
            at_left = l["bbox"][0] <= left + 2.5
            new = prev is None
            if prev is not None:
                same_col = prev["page"] == l["page"] and prev["col"] == l["col"]
                gap = l["bbox"][1] - prev["bbox"][3] if same_col else 0
                prev_indented = prev["bbox"][0] > col_left[(prev["page"], prev["col"])] + 4
                if at_left and (prev_indented or gap > 0.45 * lh or
                                (l["block"] != prev["block"] and same_col)):
                    new = True
                if not same_col and at_left and prev["text"].rstrip().endswith("."):
                    new = True
            if new:
                entries.append({"key": "", "lines": [l]})
            else:
                entries[-1]["lines"].append(l)
            prev = l

    out = []
    for i, e in enumerate(entries):
        text = clean_text("\n".join(l["text"] for l in e["lines"]))
        text = re.sub(r"^\s*\[\d{1,3}\]\s*", "", text)
        if len(text) < 15:
            continue
        l0 = e["lines"][0]
        x0 = min(l["bbox"][0] for l in e["lines"] if l["page"] == l0["page"])
        y1 = max(l["bbox"][3] for l in e["lines"] if l["page"] == l0["page"])
        x1 = max(l["bbox"][2] for l in e["lines"] if l["page"] == l0["page"])
        ym = YEAR_RE.search(text)
        out.append(RefEntry(index=len(out), key=e["key"], text=text, page=l0["page"],
                            bbox=(x0, l0["bbox"][1], x1, y1), year=ym.group(1) if ym else ""))
    return out


# ---------------------------------------------------------------------------
def _expand_nums(s: str) -> list[str]:
    out = []
    for part in re.split(r"\s*,\s*", s):
        m = re.match(r"(\d+)\s*[\-–]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < b - a < 30:
                out += [str(x) for x in range(a, b + 1)]
        elif part.strip().isdigit():
            out.append(part.strip())
    return out


def match_author_year(refs: list[RefEntry], surname: str, year: str) -> RefEntry | None:
    best, best_pos = None, 1e9
    sn = surname.lower()
    for r in refs:
        if r.year != year:
            continue
        head = r.text[: r.text.find(year)] if year in r.text else r.text[:150]
        m = re.search(rf"\b{re.escape(sn)}\b", head.lower())
        if m and m.start() < best_pos:
            best, best_pos = r, m.start()
    return best


def _ref_at(refs: list[RefEntry], page: int, y: float, x: float | None) -> RefEntry | None:
    """Mục tham khảo tại điểm đích của link. Anchor của LaTeX thường nằm ngay trên đầu mục."""
    cands = [r for r in refs if r.page == page and
             (x is None or r.bbox[0] - 30 <= x <= r.bbox[2] + 30)]
    if not cands:
        return None
    below = [(r.bbox[1] - y, r) for r in cands if -4 <= r.bbox[1] - y <= 30]
    if below:
        return min(below, key=lambda t: t[0])[1]
    inside = [r for r in cands if r.bbox[1] <= y <= r.bbox[3]]
    return inside[0] if inside else None


def _link_target(doc: fitz.Document, link: dict, names: dict | None) -> tuple[int, float, float | None] | None:
    """(trang, y, x) theo tọa độ trang (gốc trên-trái) của đích một link nội bộ."""
    page = link.get("page", -1)
    to = link.get("to")
    raw_pdf_coords = link.get("kind") == fitz.LINK_NAMED
    if (page is None or page < 0) and link.get("kind") == fitz.LINK_NAMED:
        name = link.get("nameddest") or link.get("name")
        if names and name in names:
            tgt = names[name]
            page = tgt.get("page", -1)
            to = tgt.get("to")
    if page is None or page < 0 or page >= doc.page_count:
        return None
    if to is None:
        return page, 0.0, None
    try:
        x, y = float(to[0]), float(to[1])
    except (TypeError, IndexError):
        x, y = to.x, to.y
    if raw_pdf_coords:
        # named destination: PyMuPDF trả về tọa độ PDF (gốc dưới-trái) -> đổi sang tọa độ trang
        p = fitz.Point(x, y) * doc[page].transformation_matrix
        x, y = p.x, p.y
    return page, y, x


def words_window(page: fitz.Page, sel_rects: list[tuple], after: int = 25) -> tuple[list, str]:
    """Các từ từ vị trí chọn đến `after` từ phía sau, kèm chuỗi văn bản."""
    words = page.get_text("words")
    if not words:
        return [], ""
    idx = []
    for i, w in enumerate(words):
        wr = fitz.Rect(w[:4])
        for r in sel_rects:
            if wr.intersects(fitz.Rect(r)) and (wr & fitz.Rect(r)).get_area() > 0.3 * wr.get_area():
                idx.append(i)
                break
    if not idx:
        return [], ""
    end = max(idx) + 1
    stop = min(len(words), end + after)
    abbrev = re.compile(r"^(al|e\.g|i\.e|etc|Fig|Eq|Sec|vs|cf|resp|approx)\.$|^[A-Z]\.$", re.I)
    for k in range(max(idx), stop):
        tok = words[k][4]
        # dừng ở cuối câu (trích dẫn thường nằm cùng câu với thuật ngữ)
        if k > max(idx) and re.search(r"[.!?]$", tok) and not abbrev.search(tok) \
                and not re.match(r"^\d+[a-z]?\)?[.]$", tok):
            stop = k + 1
            break
        if k == max(idx) and re.search(r"[.!?]$", tok) and not abbrev.search(tok):
            stop = k + 1
            break
    win = words[min(idx): stop]
    return win, " ".join(w[4] for w in win)


def find_citation(doc: fitz.Document, refs: list[RefEntry], page_no: int, sel_rects: list[tuple],
                  names: dict | None = None) -> CitationHit | None:
    page = doc[page_no]
    win, text = words_window(page, sel_rects)
    if not win:
        return None
    return _citation_in_window(doc, refs, page, win, text, names)


def _citation_in_window(doc, refs, page, win, text, names) -> CitationHit | None:
    # 1) hyperlink nội bộ trỏ vào phần tài liệu tham khảo
    ref_start = find_reference_section(doc)
    if refs:
        win_rects = [fitz.Rect(w[:4]) for w in win]
        links = sorted(page.get_links(), key=lambda l: (l["from"].y0, l["from"].x0))
        for lk in links:
            if lk.get("kind") not in (fitz.LINK_GOTO, fitz.LINK_NAMED):
                continue
            fr = lk["from"]
            if not any(fr.intersects(r) for r in win_rects):
                continue
            tgt = _link_target(doc, lk, names)
            if not tgt:
                continue
            tp, ty, tx = tgt
            if ref_start and tp < ref_start[0]:
                continue
            marker = page.get_textbox(fr).strip() or "liên kết"
            mk = re.fullmatch(r"\[?(\d{1,3})\]?[,;]?", marker)
            r = next((x for x in refs if mk and x.key == mk.group(1)), None) or _ref_at(refs, tp, ty, tx)
            if r:
                return CitationHit("link", marker, [r], page.number)
    # 2) [n]
    for m in NUM_CITE_RE.finditer(text):
        keys = _expand_nums(m.group(1))
        found = [r for k in keys for r in refs if r.key == k]
        if found:
            return CitationHit("numeric", m.group(0), found, page.number)
    # 3) (Tác giả et al., năm)
    for m in AY_CITE_RE.finditer(text):
        r = match_author_year(refs, m.group(1), m.group(2))
        if r:
            return CitationHit("author-year", m.group(0), [r], page.number)
    return None


def find_citation_anywhere(doc: fitz.Document, refs: list[RefEntry], term: str,
                           names: dict | None = None, skip_page: int = -1) -> CitationHit | None:
    """Nếu chỗ đang chọn không có trích dẫn: tìm lần xuất hiện khác của thuật ngữ có kèm trích dẫn."""
    ref_start = find_reference_section(doc)
    last = ref_start[0] if ref_start else doc.page_count - 1
    for pno in range(0, last + 1):
        page = doc[pno]
        for hit in page.search_for(term, quads=False)[:6]:
            if ref_start and pno == ref_start[0] and hit.y0 > ref_start[1]:
                continue
            win, text = words_window(page, [tuple(hit)], after=14)
            if not win:
                continue
            c = _citation_in_window(doc, refs, page, win, text, names)
            if c:
                return c
    return None


# ---------------------------------------------------------------------------
@dataclass
class Passage:
    page: int
    text: str
    score: float
    rect: tuple | None = None


def _term_regex(term: str) -> re.Pattern:
    tokens = [re.escape(x) for x in re.split(r"[\s\-]+", term.strip()) if x]
    t = r"[\s\-]*".join(tokens)
    has_caps = any(c.isupper() for c in term[1:])
    return re.compile(rf"(?<![\w]){t}s?(?![\w])", 0 if has_caps else re.I)


def looks_like_table(raw_block: str) -> bool:
    """Khối chữ của bảng: nhiều dòng rất ngắn, hoặc phần lớn token là số."""
    lines = [l for l in raw_block.splitlines() if l.strip()]
    if len(lines) >= 4:
        avg_words = sum(len(l.split()) for l in lines) / len(lines)
        if avg_words < 3.5:
            return True
    return not looks_like_prose(clean_text(raw_block))


def looks_like_prose(s: str) -> bool:
    """Câu văn xuôi: đủ từ thường, ít token số, có từ chức năng tiếng Anh."""
    toks = s.split()
    if len(toks) < 5:
        return False
    numeric = sum(1 for t in toks if re.search(r"\d", t))
    lower = sum(1 for t in toks if re.fullmatch(r"[a-z][a-z\-']*[,.;:]?", t))
    func = sum(1 for t in toks if t.lower().strip(",.;:") in
               {"the", "a", "an", "of", "is", "are", "to", "in", "and", "we", "which", "that", "for", "with"})
    return numeric / len(toks) < 0.3 and lower / len(toks) >= 0.35 and func >= 1


def find_definition_passages(doc: fitz.Document, term: str, limit: int = 3) -> list[Passage]:
    rx = _term_regex(term)
    ref_start = find_reference_section(doc)
    out: list[Passage] = []
    seen = set()
    intro_seen = False
    for pno in range(doc.page_count):
        if ref_start and pno > ref_start[0]:
            break
        page = doc[pno]
        for b in page.get_text("blocks"):
            if b[6] != 0:
                continue
            if ref_start and pno == ref_start[0] and b[1] >= ref_start[1]:
                continue
            raw = b[4]
            if re.match(r"^\s*(\d+\.?\s*)?Introduction\b", raw, re.I):
                intro_seen = True
            text = clean_text(raw)
            if not rx.search(text) or looks_like_table(raw):
                continue
            for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", text):
                if not rx.search(sent) or len(sent) < 25 or not looks_like_prose(sent):
                    continue
                key = sent[:80]
                if key in seen:
                    continue
                seen.add(key)
                low = sent.lower()
                score = 1.0
                for pat, w in DEF_CUES:
                    if re.search(pat, low):
                        score += w
                if re.search(rf"\(\s*{re.escape(term)}\s*\)", sent) or \
                        re.search(rf"{re.escape(term)}\s*\(", sent):
                    score += 3.0
                if pno == 0:
                    score += 2.5 if not intro_seen else 1.5
                elif pno <= 2:
                    score += 1.0
                if len(sent) > 450:
                    score -= 1.5
                if re.match(r"^(Table|Figure|Fig\.)\s*\d", sent):
                    score -= 2.0
                m = rx.search(sent)
                if m and m.start() < 40:
                    score += 0.5
                out.append(Passage(pno, sent if len(sent) < 700 else sent[:697] + "…", score,
                                   tuple(b[:4])))
    out.sort(key=lambda p: (-p.score, p.page))
    return out[:limit]


# ---------------------------------------------------------------------------
def _best_long_form(sf: str, lf: str) -> str | None:
    s_idx, l_idx = len(sf) - 1, len(lf) - 1
    while s_idx >= 0:
        c = sf[s_idx].lower()
        if not c.isalnum():
            s_idx -= 1
            continue
        while (l_idx >= 0 and lf[l_idx].lower() != c) or \
                (s_idx == 0 and l_idx > 0 and lf[l_idx - 1].isalnum()):
            l_idx -= 1
        if l_idx < 0:
            return None
        l_idx -= 1
        s_idx -= 1
    l_idx = lf.rfind(" ", 0, l_idx + 1) + 1
    res = lf[l_idx:].strip()
    return res if len(res) > len(sf) else None


def doc_plain_text(doc: fitz.Document, max_pages: int | None = None) -> str:
    n = doc.page_count if max_pages is None else min(max_pages, doc.page_count)
    return clean_text("\n".join(doc[i].get_text() for i in range(n)))


def find_acronym(text: str, term: str) -> tuple[str, str] | None:
    """Trả về (viết tắt, dạng đầy đủ) liên quan đến `term` nếu tìm được trong văn bản."""
    term = term.strip()
    if not term:
        return None
    esc = re.escape(term)
    # term là viết tắt: "... long form (TERM)"
    if len(term) <= 12 and re.search(r"[A-Z]", term):
        for m in re.finditer(rf"\(\s*{esc}s?\s*[;,)]", text):
            before = text[max(0, m.start() - 160): m.start()]
            words = before.split()
            n = min(len(term) + 5, len(term) * 2)
            cand = " ".join(words[-n:])
            lf = _best_long_form(term, cand)
            if lf:
                return term, lf
        # "TERM (long form)"
        for m in re.finditer(rf"(?<![\w]){esc}\s*\(([^()]{{4,80}})\)", text):
            inner = m.group(1)
            if _best_long_form(term, inner):
                return term, inner.strip()
    # term là dạng đầy đủ: "Long Form (LF)"
    m = re.search(rf"{_term_regex(term).pattern}\s*\(\s*([A-Z][A-Za-z0-9\-]{{1,11}})\s*\)",
                  text, re.I)
    if m:
        return m.group(1), term
    return None


# ---------------------------------------------------------------------------
def guess_metadata(doc: fitz.Document) -> dict:
    """Đoán metadata cho file PDF nhập từ máy: arXiv id, DOI, tiêu đề."""
    out: dict = {}
    first = doc[0].get_text() if doc.page_count else ""
    m = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})(v\d+)?", first)
    if m:
        out["arxiv_id"] = m.group(1)
    d = re.search(r"\b(10\.\d{4,9}/[^\s\"<>]+)", first)
    if d:
        out["doi"] = d.group(1).rstrip(".,;")
    title = (doc.metadata or {}).get("title", "").strip()
    if not title or len(title) < 8 or title.lower().endswith((".dvi", ".pdf", ".doc")) or \
            title.lower().startswith(("microsoft", "untitled")):
        title = ""
        if doc.page_count:
            best_size = 0.0
            spans_by_size: dict[float, list[str]] = {}
            d = doc[0].get_text("dict")
            h = doc[0].rect.height
            for b in d.get("blocks", []):
                for ln in b.get("lines", []):
                    for s in ln.get("spans", []):
                        if s["bbox"][1] > h * 0.5 or not s["text"].strip():
                            continue
                        sz = round(s["size"], 1)
                        spans_by_size.setdefault(sz, []).append(s["text"])
            for sz, texts in sorted(spans_by_size.items(), reverse=True):
                cand = " ".join(" ".join(texts).split())
                if len(cand) >= 8 and not re.match(r"^(arXiv|Published|Proceedings)", cand):
                    title = cand
                    best_size = sz
                    break
            _ = best_size
    out["title"] = title[:300]
    author = (doc.metadata or {}).get("author", "").strip()
    if author:
        out["authors"] = author
    return out
