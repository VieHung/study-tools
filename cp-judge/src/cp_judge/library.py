"""Thao tác thư viện: tạo bài từ đề đã clone."""
from __future__ import annotations

import shutil
import tomllib
from pathlib import Path

from . import fetch as _fetch
from . import problem, proc
from .problem import SOURCES, Problem


def from_fetched(f: _fetch.Fetched, root: Path | None = None) -> Problem:
    root = Path(root) if root else problem.library_root()
    slug = problem.slugify(f.source, f.code)
    if (root / slug / "problem.toml").is_file():
        return problem.load(root / slug)  # đã có: không ghi đè code/test của người dùng
    p = problem.create(root, slug, f.title, f.source, url=f.url, time_limit_ms=f.time_limit_ms,
                       memory_mb=f.memory_mb)
    (p.dir / "statement.md").write_text(f.statement_md, encoding="utf-8")
    for i, (inp, out) in enumerate(f.samples, 1):
        (p.dir / "tests" / f"sample-{i:02d}.in").write_text(inp, encoding="utf-8")
        (p.dir / "tests" / f"sample-{i:02d}.out").write_text(out, encoding="utf-8")
    p.verified = {"level": "samples", "rounds": 0, "date": ""}
    p.save()
    return p


def clone(url: str, root: Path | None = None, html: str | None = None) -> Problem:
    f = _fetch.parse(url, html) if html is not None else _fetch.fetch(url)
    return from_fetched(f, root)


def new_from_dir(src: Path, slug: str) -> Problem:
    """Tạo bài từ thư mục nháp (meta.toml, statement.md, theory.md, gen/, tests/sample-*). ValueError nếu nháp sai."""
    meta_f = src / "meta.toml"
    if not meta_f.is_file() or not (src / "statement.md").is_file():
        raise ValueError(f"{src} phải có meta.toml và statement.md")
    bad = [f.name for f in (src / "tests").glob("*.out") if not f.name.startswith("sample")] \
        if (src / "tests").is_dir() else []
    if bad:
        raise ValueError("Không được tự viết file .out (trừ sample-*): " + ", ".join(sorted(bad))
                         + ". Hãy dùng `cpj gentest` để sinh đáp án từ sol đã kiểm chứng.")
    meta = tomllib.loads(meta_f.read_text(encoding="utf-8"))
    title = meta.pop("title", slug)
    source = meta.pop("source", "authored")
    if source not in SOURCES:
        raise ValueError(f"source không hợp lệ: {source}")
    allowed = {k: v for k, v in meta.items() if k in Problem.FIELDS}
    p = problem.create(problem.library_root(), slug, title, source, **allowed)
    for name in ("statement.md", "theory.md"):
        if (src / name).is_file():
            shutil.copy(src / name, p.dir / name)
    if (src / "gen").is_dir():
        shutil.copytree(src / "gen", p.dir / "gen", dirs_exist_ok=True)
    if (src / "tests").is_dir():
        for f in (src / "tests").glob("sample*"):
            shutil.copy(f, p.dir / "tests" / f.name)
    return p


def seed_first_run() -> None:
    """Bản đóng gói, lần đầu chạy (chưa có thư mục thư viện): thêm các bài mẫu để có cái mà thử."""
    src = proc.bundle_dir()
    if src is None or problem.library_root().exists() or not (src / "seed").is_dir():
        return
    for d in sorted((src / "seed").iterdir()):
        if (d / "meta.toml").is_file():
            new_from_dir(d, d.name)
