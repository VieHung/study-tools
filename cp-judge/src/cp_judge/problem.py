"""Mô hình một bài: thư mục <slug>/ với problem.toml, statement.md, tests/, gen/."""
from __future__ import annotations

import os
import re
import threading
import tomllib
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import tomli_w

from .config import DEFAULT_LIBRARY, Settings
from .proc import replace_file

_lock = threading.Lock()
last_errors: list[str] = []  # bài bị bỏ qua ở lần list_problems() gần nhất

SOURCES = ("vnoj", "codeforces", "atcoder", "ttud", "authored", "pasted")
SOURCE_PREFIX = {"codeforces": "cf", "atcoder": "atc"}
MAIN_TEMPLATE = """#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    return 0;
}
"""


@dataclass
class TestCase:
    __test__ = False  # không phải test của pytest
    name: str
    input: Path
    output: Path
    sample: bool


def _default_verified() -> dict:
    return {"level": "none", "rounds": 0, "date": ""}


@dataclass
class Problem:
    dir: Path
    slug: str
    title: str
    source: str
    url: str = ""
    time_limit_ms: int = 1000
    memory_mb: int = 256
    tags: list[str] = field(default_factory=list)
    checker: str = "tokens"
    solution: str = "main.cpp"
    status: str = "todo"
    verified: dict = field(default_factory=_default_verified)

    FIELDS = ("title", "source", "url", "time_limit_ms", "memory_mb", "tags", "checker",
              "solution", "status")

    def solution_path(self) -> Path:
        p = Path(self.solution).expanduser()
        return p if p.is_absolute() else self.dir / p

    def tests(self) -> list[TestCase]:
        tdir = self.dir / "tests"
        if not tdir.is_dir():
            return []
        cases = []
        for f in tdir.glob("*.in"):
            out = f.with_suffix(".out")
            if out.is_file():
                name = f.stem
                cases.append(TestCase(name, f, out, name.startswith("sample")))
        cases.sort(key=lambda c: (not c.sample, _natural_key(c.name)))
        return cases

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in self.FIELDS}
        d["verified"] = dict(self.verified)
        return d

    def save(self) -> None:
        """Ghi toàn bộ — chỉ dùng khi vừa tạo bài. Cập nhật vài trường thì dùng `update()`."""
        _write_toml(self.dir, self.to_dict())


def _write_toml(dir: Path, data: dict) -> None:
    """Ghi atomic (file tạm + os.replace) để không ai đọc phải file ghi dở."""
    dir.mkdir(parents=True, exist_ok=True)
    tmp = dir / f".problem.toml.{os.getpid()}.{threading.get_ident()}.tmp"
    tmp.write_text(tomli_w.dumps(data), encoding="utf-8")
    replace_file(tmp, dir / "problem.toml")


def update(dir: Path, **fields) -> Problem:
    """Đọc lại problem.toml, chỉ đổi các trường được truyền, ghi atomic.

    Tránh ghi đè bằng bản cũ trong bộ nhớ: `cpj verify` chạy vài phút trong khi người dùng vẫn
    chấm bài (đổi status) hoặc đổi file lời giải."""
    dir = Path(dir)
    with _lock:
        p = load(dir)
        for k, v in fields.items():
            if k not in Problem.FIELDS and k != "verified":
                raise TypeError(f"Trường không hợp lệ: {k}")
            setattr(p, k, v)
        _write_toml(dir, p.to_dict())
    return p


def _natural_key(s: str) -> list:
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def library_root() -> Path:
    env = os.environ.get("CPJ_HOME")
    if env:
        return Path(env).expanduser()
    s = Settings.load()
    return Path(s.library_root).expanduser() if s.library_root else DEFAULT_LIBRARY


def load(dir: Path) -> Problem:
    dir = Path(dir)
    raw = tomllib.loads((dir / "problem.toml").read_text(encoding="utf-8"))
    p = Problem(dir=dir, slug=dir.name, title=raw.get("title", dir.name),
                source=raw.get("source", "pasted"))
    for k in Problem.FIELDS:
        if k in raw:
            setattr(p, k, raw[k])
    p.verified = {**_default_verified(), **raw.get("verified", {})}
    return p


def create(root: Path, slug: str, title: str, source: str, **meta) -> Problem:
    d = Path(root) / slug
    (d / "tests").mkdir(parents=True, exist_ok=True)
    p = Problem(dir=d, slug=slug, title=title, source=source)
    for k, v in meta.items():
        if not hasattr(p, k):
            raise TypeError(f"Trường không hợp lệ: {k}")
        setattr(p, k, v)
    main = d / "main.cpp"
    if p.solution == "main.cpp" and not main.exists():
        main.write_text(MAIN_TEMPLATE, encoding="utf-8")
    p.save()
    return p


def list_problems(root: Path | None = None) -> list[Problem]:
    root = Path(root) if root else library_root()
    last_errors.clear()
    if not root.is_dir():
        return []
    out = []
    for d in sorted(root.iterdir()):
        if not (d / "problem.toml").is_file():
            continue
        try:
            out.append(load(d))
        except (tomllib.TOMLDecodeError, OSError, TypeError, ValueError) as e:
            last_errors.append(f"{d.name}: problem.toml lỗi ({e})")
    return out


def get(slug: str, root: Path | None = None) -> Problem:
    d = (Path(root) if root else library_root()) / slug
    if not (d / "problem.toml").is_file():
        raise KeyError(slug)
    return load(d)


def _ascii(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def slugify(source: str, code: str) -> str:
    return f"{SOURCE_PREFIX.get(source, source)}-{_ascii(code)}"
