"""Lưu trữ SQLite: bài báo, highlight, cụm bài toán, bảng kết quả, sổ thuật ngữ."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    authors TEXT NOT NULL DEFAULT '',
    year INTEGER,
    venue TEXT NOT NULL DEFAULT '',
    doi TEXT NOT NULL DEFAULT '',
    arxiv_id TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    pdf_path TEXT NOT NULL DEFAULT '',
    abstract TEXT NOT NULL DEFAULT '',
    auto_added INTEGER NOT NULL DEFAULT 0,
    starred INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    added_at TEXT NOT NULL,
    last_opened TEXT,
    last_page INTEGER NOT NULL DEFAULT 0,
    zoom REAL
);
CREATE TABLE IF NOT EXISTS highlights (
    id INTEGER PRIMARY KEY,
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    page INTEGER NOT NULL,
    rects TEXT NOT NULL,
    color TEXT NOT NULL,
    text TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clusters (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS paper_clusters (
    paper_id INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
    cluster_id INTEGER NOT NULL REFERENCES clusters(id) ON DELETE CASCADE,
    PRIMARY KEY (paper_id, cluster_id)
);
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY,
    cluster_id INTEGER NOT NULL REFERENCES clusters(id) ON DELETE CASCADE,
    paper_id INTEGER REFERENCES papers(id) ON DELETE CASCADE,
    dataset TEXT NOT NULL DEFAULT '',
    metric TEXT NOT NULL DEFAULT '',
    value TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    page INTEGER
);
CREATE TABLE IF NOT EXISTS glossary (
    id INTEGER PRIMARY KEY,
    term TEXT NOT NULL UNIQUE COLLATE NOCASE,
    translation TEXT NOT NULL DEFAULT '',
    expansion TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    passage TEXT NOT NULL DEFAULT '',
    source_title TEXT NOT NULL DEFAULT '',
    source_paper_id INTEGER REFERENCES papers(id) ON DELETE SET NULL,
    source_page INTEGER,
    wiki TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS qa (
    id INTEGER PRIMARY KEY,
    paper_id INTEGER REFERENCES papers(id) ON DELETE CASCADE,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tcache (
    src TEXT PRIMARY KEY,
    dst TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_hl_paper ON highlights(paper_id);
CREATE INDEX IF NOT EXISTS idx_res_cluster ON results(cluster_id);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(papers)")}
        if "starred" not in cols:
            self.conn.execute("ALTER TABLE papers ADD COLUMN starred INTEGER NOT NULL DEFAULT 0")
        if "notes" not in cols:
            self.conn.execute("ALTER TABLE papers ADD COLUMN notes TEXT NOT NULL DEFAULT ''")

    # ---- helpers -------------------------------------------------------
    def _exec(self, sql: str, args: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self.conn.execute(sql, tuple(args))
            self.conn.commit()
            return cur

    def _all(self, sql: str, args: Iterable[Any] = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute(sql, tuple(args)).fetchall()]

    def _one(self, sql: str, args: Iterable[Any] = ()) -> dict | None:
        with self._lock:
            r = self.conn.execute(sql, tuple(args)).fetchone()
            return dict(r) if r else None

    def _update(self, table: str, row_id: int, fields: dict) -> None:
        if not fields:
            return
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._exec(f"UPDATE {table} SET {cols} WHERE id = ?", [*fields.values(), row_id])

    # ---- papers --------------------------------------------------------
    PAPER_FIELDS = ("title", "authors", "year", "venue", "doi", "arxiv_id", "url",
                    "pdf_path", "abstract", "auto_added")

    def add_paper(self, **fields) -> int:
        data = {k: v for k, v in fields.items() if k in self.PAPER_FIELDS and v is not None}
        data["added_at"] = now()
        cols = ", ".join(data)
        qs = ", ".join("?" for _ in data)
        return self._exec(f"INSERT INTO papers ({cols}) VALUES ({qs})", data.values()).lastrowid

    def update_paper(self, pid: int, **fields) -> None:
        allowed = set(self.PAPER_FIELDS) | {"last_opened", "last_page", "zoom", "starred", "notes"}
        self._update("papers", pid, {k: v for k, v in fields.items() if k in allowed})

    def paper(self, pid: int) -> dict | None:
        return self._one("SELECT * FROM papers WHERE id = ?", [pid])

    def papers(self, cluster_id: int | None = None, starred: bool = False) -> list[dict]:
        if starred:
            return self._all("SELECT * FROM papers WHERE starred = 1 "
                             "ORDER BY COALESCE(last_opened, added_at) DESC")
        if cluster_id:
            return self._all(
                "SELECT p.* FROM papers p JOIN paper_clusters pc ON pc.paper_id = p.id "
                "WHERE pc.cluster_id = ? ORDER BY COALESCE(p.last_opened, p.added_at) DESC",
                [cluster_id])
        return self._all("SELECT * FROM papers ORDER BY COALESCE(last_opened, added_at) DESC")

    def find_paper(self, doi: str = "", arxiv_id: str = "", pdf_path: str = "") -> dict | None:
        if doi:
            r = self._one("SELECT * FROM papers WHERE lower(doi) = lower(?)", [doi])
            if r:
                return r
        if arxiv_id:
            r = self._one("SELECT * FROM papers WHERE arxiv_id = ?", [arxiv_id])
            if r:
                return r
        if pdf_path:
            return self._one("SELECT * FROM papers WHERE pdf_path = ?", [pdf_path])
        return None

    def delete_paper(self, pid: int) -> None:
        self._exec("DELETE FROM papers WHERE id = ?", [pid])

    # ---- highlights ----------------------------------------------------
    def add_highlight(self, paper_id: int, page: int, rects: list, color: str,
                      text: str, note: str = "") -> int:
        return self._exec(
            "INSERT INTO highlights (paper_id, page, rects, color, text, note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [paper_id, page, json.dumps(rects), color, text, note, now()]).lastrowid

    def highlights(self, paper_id: int) -> list[dict]:
        rows = self._all("SELECT * FROM highlights WHERE paper_id = ? ORDER BY page, id", [paper_id])
        for r in rows:
            r["rects"] = json.loads(r["rects"])
        return rows

    def update_highlight(self, hid: int, **fields) -> None:
        self._update("highlights", hid, {k: v for k, v in fields.items() if k in ("color", "note")})

    def delete_highlight(self, hid: int) -> None:
        self._exec("DELETE FROM highlights WHERE id = ?", [hid])

    # ---- clusters ------------------------------------------------------
    def add_cluster(self, name: str, description: str = "") -> int:
        return self._exec("INSERT INTO clusters (name, description, created_at) VALUES (?, ?, ?)",
                          [name, description, now()]).lastrowid

    def clusters(self) -> list[dict]:
        return self._all(
            "SELECT c.*, (SELECT COUNT(*) FROM paper_clusters pc WHERE pc.cluster_id = c.id) AS n "
            "FROM clusters c ORDER BY c.name COLLATE NOCASE")

    def cluster(self, cid: int) -> dict | None:
        return self._one("SELECT * FROM clusters WHERE id = ?", [cid])

    def update_cluster(self, cid: int, **fields) -> None:
        self._update("clusters", cid,
                     {k: v for k, v in fields.items() if k in ("name", "description", "notes")})

    def delete_cluster(self, cid: int) -> None:
        self._exec("DELETE FROM clusters WHERE id = ?", [cid])

    def paper_clusters(self, pid: int) -> list[int]:
        return [r["cluster_id"] for r in
                self._all("SELECT cluster_id FROM paper_clusters WHERE paper_id = ?", [pid])]

    def set_paper_in_cluster(self, pid: int, cid: int, member: bool) -> None:
        if member:
            self._exec("INSERT OR IGNORE INTO paper_clusters (paper_id, cluster_id) VALUES (?, ?)",
                       [pid, cid])
        else:
            self._exec("DELETE FROM paper_clusters WHERE paper_id = ? AND cluster_id = ?", [pid, cid])

    # ---- results table -------------------------------------------------
    def results(self, cid: int) -> list[dict]:
        return self._all(
            "SELECT r.*, COALESCE(p.title, '') AS paper_title FROM results r "
            "LEFT JOIN papers p ON p.id = r.paper_id WHERE r.cluster_id = ? ORDER BY r.id", [cid])

    def add_result(self, cid: int, paper_id: int | None, dataset: str = "", metric: str = "",
                   value: str = "", note: str = "", page: int | None = None) -> int:
        if paper_id:
            self.set_paper_in_cluster(paper_id, cid, True)
        return self._exec(
            "INSERT INTO results (cluster_id, paper_id, dataset, metric, value, note, page) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", [cid, paper_id, dataset, metric, value, note, page]
        ).lastrowid

    def update_result(self, rid: int, **fields) -> None:
        self._update("results", rid, {k: v for k, v in fields.items()
                                      if k in ("paper_id", "dataset", "metric", "value", "note", "page")})

    def delete_result(self, rid: int) -> None:
        self._exec("DELETE FROM results WHERE id = ?", [rid])

    def distinct_values(self, cid: int, column: str) -> list[str]:
        assert column in ("dataset", "metric")
        return [r["v"] for r in self._all(
            f"SELECT DISTINCT {column} AS v FROM results WHERE cluster_id = ? AND {column} != '' "
            f"ORDER BY {column} COLLATE NOCASE", [cid])]

    # ---- glossary ------------------------------------------------------
    GLOSS_FIELDS = ("translation", "expansion", "explanation", "passage", "source_title",
                    "source_paper_id", "source_page", "wiki")

    def glossary(self, query: str = "") -> list[dict]:
        if query:
            q = f"%{query}%"
            return self._all("SELECT * FROM glossary WHERE term LIKE ? OR translation LIKE ? "
                             "OR expansion LIKE ? ORDER BY term COLLATE NOCASE", [q, q, q])
        return self._all("SELECT * FROM glossary ORDER BY term COLLATE NOCASE")

    def gloss(self, term: str) -> dict | None:
        return self._one("SELECT * FROM glossary WHERE term = ? COLLATE NOCASE", [term.strip()])

    def save_gloss(self, term: str, **fields) -> int:
        term = term.strip()
        data = {k: v for k, v in fields.items() if k in self.GLOSS_FIELDS}
        existing = self.gloss(term)
        if existing:
            data["updated_at"] = now()
            self._update("glossary", existing["id"], data)
            return existing["id"]
        data.update(term=term, created_at=now(), updated_at=now())
        cols = ", ".join(data)
        qs = ", ".join("?" for _ in data)
        return self._exec(f"INSERT INTO glossary ({cols}) VALUES ({qs})", data.values()).lastrowid

    def delete_gloss(self, gid: int) -> None:
        self._exec("DELETE FROM glossary WHERE id = ?", [gid])

    # ---- Q&A + translation cache --------------------------------------
    def add_qa(self, paper_id: int | None, q: str, a: str) -> None:
        self._exec("INSERT INTO qa (paper_id, question, answer, created_at) VALUES (?, ?, ?, ?)",
                   [paper_id, q, a, now()])

    def qa(self, paper_id: int | None) -> list[dict]:
        return self._all("SELECT * FROM qa WHERE paper_id IS ? ORDER BY id", [paper_id])

    def cached_translation(self, src: str) -> str | None:
        r = self._one("SELECT dst FROM tcache WHERE src = ?", [src])
        return r["dst"] if r else None

    def cache_translation(self, src: str, dst: str) -> None:
        self._exec("INSERT OR REPLACE INTO tcache (src, dst) VALUES (?, ?)", [src, dst])
