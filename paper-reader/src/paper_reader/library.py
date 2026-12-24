"""Các thao tác thư viện chạy trong luồng nền: nhập PDF, tải bài, tra thuật ngữ."""
from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Callable

import pymupdf as fitz

from . import fetcher, pdftext, translate
from .config import papers_dir
from .db import Database

Progress = Callable[[str], None]


def store_meta(db: Database, m: fetcher.PaperMeta, pdf_path: str, auto: bool = False) -> int:
    existing = db.find_paper(doi=m.doi, arxiv_id=m.arxiv_id)
    fields = dict(title=m.title, authors=m.authors_str, year=m.year, venue=m.venue, doi=m.doi,
                  arxiv_id=m.arxiv_id, url=m.url, abstract=m.abstract)
    if existing:
        upd = {k: v for k, v in fields.items() if v and not existing.get(k)}
        if pdf_path and not (existing["pdf_path"] and Path(existing["pdf_path"]).exists()):
            upd["pdf_path"] = pdf_path
        if not auto and existing["auto_added"]:
            upd["auto_added"] = 0
        db.update_paper(existing["id"], **upd)
        return existing["id"]
    return db.add_paper(**fields, pdf_path=pdf_path, auto_added=1 if auto else 0)


def fetch_into_library(db: Database, m: fetcher.PaperMeta, progress: Progress = lambda s: None,
                       auto: bool = False) -> int:
    existing = db.find_paper(doi=m.doi, arxiv_id=m.arxiv_id)
    if existing and existing["pdf_path"] and Path(existing["pdf_path"]).exists():
        progress("Bài này đã có trong thư viện.")
        if not auto and existing["auto_added"]:
            db.update_paper(existing["id"], auto_added=0)
        return existing["id"]
    m = fetcher.complete_for_download(m, progress)
    path = fetcher.download_pdf(m, papers_dir(), progress)
    if not m.title:  # tải thẳng từ link PDF: lấy tiêu đề/tác giả từ chính file
        with fitz.open(path) as doc:
            guess = pdftext.guess_metadata(doc)
        m.title = guess.get("title", "") or path.stem
        if guess.get("authors") and not m.authors:
            m.authors = [a.strip() for a in re.split(r"[;,]| and ", guess["authors"]) if a.strip()]
        m.arxiv_id = m.arxiv_id or guess.get("arxiv_id", "")
        m.doi = m.doi or guess.get("doi", "")
    return store_meta(db, m, str(path), auto=auto)


def import_local(db: Database, path: str, progress: Progress = lambda s: None) -> int:
    src = Path(path).expanduser().resolve()
    existing = db.find_paper(pdf_path=str(src))
    if existing:
        return existing["id"]
    with fitz.open(src) as doc:
        guess = pdftext.guess_metadata(doc)
    m = fetcher.PaperMeta(title=guess.get("title", "") or src.stem,
                          arxiv_id=guess.get("arxiv_id", ""), doi=guess.get("doi", ""))
    if guess.get("authors"):
        m.authors = [a.strip() for a in re.split(r"[;,]| and ", guess["authors"]) if a.strip()]
    try:
        progress("Đang tra thông tin bài báo…")
        if m.arxiv_id:
            with fetcher.client() as c:
                a = fetcher.arxiv_by_id(c, m.arxiv_id)
            if a:
                a.pdf_urls = []
                m = a
        elif m.doi:
            with fetcher.client() as c:
                o = fetcher.openalex_by_doi(c, m.doi)
            if o:
                o.merge(m)
                m = o
    except Exception:  # noqa: BLE001 - metadata online là tùy chọn
        pass
    dest = papers_dir() / src.name
    if src.parent != papers_dir():
        i = 2
        while dest.exists():
            dest = papers_dir() / f"{src.stem}-{i}{src.suffix}"
            i += 1
        shutil.copy2(src, dest)
    else:
        dest = src
    dup = db.find_paper(doi=m.doi, arxiv_id=m.arxiv_id)
    if dup and dup["pdf_path"] and Path(dup["pdf_path"]).exists():
        if dest != src:
            dest.unlink(missing_ok=True)
        return dup["id"]
    return store_meta(db, m, str(dest))


# ---------------------------------------------------------------------------
def clean_term(s: str) -> str:
    s = pdftext.clean_text(s)
    s = pdftext.NUM_CITE_RE.sub("", s)
    s = re.sub(r"\((?:[^()]*?(?:19|20)\d{2}[a-z]?[^()]*)\)", "", s)
    s = re.sub(r"\bet al\.?", "", s)
    return s.strip(" \t,.;:()[]{}\"'“”")


def lookup_term(db: Database, paper: dict, page_no: int, sel_rects: list, raw_term: str,
                progress: Progress = lambda s: None, engine: str = "google") -> dict:
    term = clean_term(raw_term)
    res: dict = {"term": term, "raw": raw_term, "errors": []}
    if not term:
        res["errors"].append("Không có thuật ngữ để tra.")
        return res

    doc = fitz.open(paper["pdf_path"])
    try:
        # 1) viết tắt / dạng đầy đủ trong bài đang đọc
        text = pdftext.doc_plain_text(doc)
        acr = pdftext.find_acronym(text, term)
        if acr:
            res["acronym"] = acr

        # 2) dịch nghĩa (với từ viết tắt thì dịch dạng đầy đủ)
        progress("Đang dịch thuật ngữ…")
        to_tr = acr[1] if acr and acr[0] == term else term
        try:
            res["translation"] = translate.translate(to_tr, db, engine)
        except translate.TranslateError as e:
            res["errors"].append(str(e))

        # 3) trích dẫn gần chỗ chọn
        progress("Đang phân tích danh sách tài liệu tham khảo…")
        refs = pdftext.extract_references(doc)
        res["n_refs"] = len(refs)
        names = None
        try:
            names = doc.resolve_names()
        except Exception:  # noqa: BLE001 - PDF cũ không có named dests
            names = None
        hit = None
        if refs:
            hit = pdftext.find_citation(doc, refs, page_no, sel_rects, names)
            if not hit:
                progress("Chỗ chọn không có trích dẫn, tìm lần xuất hiện khác của thuật ngữ…")
                hit = pdftext.find_citation_anywhere(doc, refs, term, names)
                if not hit and acr:
                    other = acr[1] if acr[0] == term else acr[0]
                    hit = pdftext.find_citation_anywhere(doc, refs, other, names)
        if hit:
            res["citation"] = {"method": hit.method, "marker": hit.marker, "page": hit.page,
                               "refs": [r.text for r in hit.refs]}

        # 4) đoạn văn trong chính bài đang đọc
        res["local_passages"] = [p.__dict__ for p in pdftext.find_definition_passages(doc, term, 2)]
    finally:
        doc.close()

    # 5) tải bài được cite và tìm đoạn định nghĩa
    if hit:
        ref_text = hit.refs[0].text
        progress("Đang tìm bài được trích dẫn…")
        try:
            meta = fetcher.resolve_reference(ref_text, progress)
        except Exception as e:  # noqa: BLE001
            meta = None
            res["errors"].append(f"Lỗi khi tìm bài được cite: {e}")
        if meta:
            cited: dict = {"title": meta.title, "year": meta.year, "authors": meta.authors_str,
                           "url": meta.url, "doi": meta.doi, "arxiv_id": meta.arxiv_id}
            try:
                pid = fetch_into_library(db, meta, progress, auto=True)
                p = db.paper(pid)
                cited.update(paper_id=pid, pdf_path=p["pdf_path"], title=p["title"] or meta.title)
                progress("Đang tìm đoạn định nghĩa trong bài được cite…")
                with fitz.open(p["pdf_path"]) as cdoc:
                    terms = [term]
                    if acr:
                        terms += [x for x in acr if x != term]
                    passages = []
                    for t in terms:
                        passages += pdftext.find_definition_passages(cdoc, t, 3)
                    passages.sort(key=lambda x: -x.score)
                    cited["passages"] = [x.__dict__ for x in passages[:3]]
                    if not acr:
                        a2 = pdftext.find_acronym(pdftext.doc_plain_text(cdoc, 4), term)
                        if a2:
                            res["acronym"] = a2
            except fetcher.FetchError as e:
                cited["error"] = str(e)
            except Exception as e:  # noqa: BLE001
                cited["error"] = f"{e.__class__.__name__}: {e}"
            res["cited"] = cited
        else:
            res["cited"] = {"error": "Không xác định được bài báo từ mục trích dẫn này."}

    # 6) Wikipedia
    progress("Đang tra Wikipedia…")
    wiki_term = term
    if res.get("acronym") and res["acronym"][0] == term:
        wiki_term = res["acronym"][1]
    try:
        w = translate.wikipedia_summary(wiki_term, db)
        if w and w["lang"] == "en" and w["extract"] and engine != "off":
            try:
                w["extract_vi"] = translate.translate(w["extract"], db, engine)
            except translate.TranslateError:
                pass
        res["wiki"] = w
    except Exception as e:  # noqa: BLE001
        res["errors"].append(f"Wikipedia: {e}")
    return res
