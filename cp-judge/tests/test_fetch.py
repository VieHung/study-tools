from pathlib import Path

import httpx
import pytest

from cp_judge import fetch, library, problem

H = Path(__file__).parent / "fixtures" / "html"


def html(name):
    return (H / name).read_text(encoding="utf-8")


def test_vnoj_lem3():
    f = fetch.parse("https://oj.vnoi.info/problem/lem3", html("vnoj_lem3.html"))
    assert (f.source, f.code, f.title) == ("vnoj", "lem3", "TRIP")
    assert len(f.samples) == 1
    assert f.samples[0][0].startswith("6\n0 1 2 1 3 4")
    assert f.samples[0][1].strip() == "8"
    assert "$N$" in f.statement_md and "~N~" not in f.statement_md
    assert "$C_{ij}$" in f.statement_md  # không bị escape thành C\_{ij}
    assert "Bình luận" not in f.statement_md and "iframe" not in f.statement_md
    assert f.time_limit_ms == 750 and f.memory_mb == 512


def test_vnoj_backtrack_a():
    f = fetch.parse("https://oj.vnoi.info/problem/backtrack_a", html("vnoj_backtrack_a.html"))
    assert f.title == "Educational Backtracking: Đi dạo"
    assert len(f.samples) == 1 and f.samples[0][0].startswith("5 4")
    assert f.samples[0][1].split() == ["11", "1", "2", "3", "5"]
    assert f.time_limit_ms == 2000 and f.memory_mb == 256


def test_atcoder():
    f = fetch.parse("https://atcoder.jp/contests/abc180/tasks/abc180_e", html("atc_abc180_e.html"))
    assert (f.source, f.code) == ("atcoder", "abc180_e")
    assert f.title == "E - Traveling Salesman among Aerial Cities"
    assert "$N$" in f.statement_md and "<var>" not in f.statement_md
    assert "Problem Statement" in f.statement_md and "問題文" not in f.statement_md
    assert f.time_limit_ms == 2000 and f.memory_mb == 1024
    assert len(f.samples) == 3


def test_codeforces_structure():
    f = fetch.parse("https://codeforces.com/problemset/problem/4/A", html("cf_4a_synthetic.html"))
    assert (f.source, f.code, f.title) == ("codeforces", "4A", "A. Watermelon")
    assert "$w$" in f.statement_md and "$$$" not in f.statement_md
    assert f.samples == [("8\n", "YES\n"), ("3\n", "NO\n")]
    assert f.time_limit_ms == 1000 and f.memory_mb == 64
    assert "time limit per test" not in f.statement_md


def test_codeforces_contest_url_code():
    f = fetch.parse("https://codeforces.com/contest/1234/problem/B2", html("cf_4a_synthetic.html"))
    assert f.code == "1234B2"


def test_fetch_blocked_raises(monkeypatch):
    body = html("cf_blocked.html")
    transport = httpx.MockTransport(lambda req: httpx.Response(403, text=body))
    monkeypatch.setattr(fetch, "_client", lambda: httpx.Client(transport=transport))
    with pytest.raises(fetch.FetchError) as e:
        fetch.fetch("https://codeforces.com/problemset/problem/4/A")
    assert "bị chặn" in str(e.value)


def test_unsupported_host():
    with pytest.raises(fetch.FetchError):
        fetch.parse("https://example.com/x", "<html></html>")


def test_clone_creates_problem(tmp_lib, monkeypatch):
    monkeypatch.setattr(fetch, "fetch", lambda url: fetch.parse(url, html("vnoj_lem3.html")))
    p = library.clone("https://oj.vnoi.info/problem/lem3")
    assert p.slug == "vnoj-lem3" and p.dir == tmp_lib / "vnoj-lem3"
    assert (p.dir / "tests" / "sample-01.in").read_text().startswith("6")
    assert (p.dir / "tests" / "sample-01.out").read_text().strip() == "8"
    assert "$N$" in (p.dir / "statement.md").read_text()
    q = problem.load(p.dir)
    assert q.verified["level"] == "samples" and q.time_limit_ms == 750 and q.url.endswith("lem3")


def test_clone_from_saved_html(tmp_lib):
    p = library.clone("https://codeforces.com/problemset/problem/4/A",
                      html=html("cf_4a_synthetic.html"))
    assert p.slug == "cf-4a" and len(p.tests()) == 2


def test_clone_existing_is_untouched(tmp_lib, monkeypatch):
    monkeypatch.setattr(fetch, "fetch", lambda url: fetch.parse(url, html("vnoj_lem3.html")))
    p = library.clone("https://oj.vnoi.info/problem/lem3")
    (p.dir / "main.cpp").write_text("// code của tôi")
    p2 = library.clone("https://oj.vnoi.info/problem/lem3")
    assert p2.slug == p.slug
    assert (p.dir / "main.cpp").read_text() == "// code của tôi"
