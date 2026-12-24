from cp_judge import checker, problem


def test_tokens_ignores_whitespace_crlf():
    assert checker.compare(b"1 2\r\n3", b"1\n2 3\n", "tokens")[0] is True


def test_tokens_wrong_message():
    ok, msg = checker.compare(b"1 2 3", b"1 2 4", "tokens")
    assert ok is False
    assert "mong đợi '3'" in msg and "nhận '4'" in msg


def test_tokens_length_mismatch():
    ok, msg = checker.compare(b"1 2", b"1", "tokens")
    assert ok is False and "thiếu" in msg
    ok, msg = checker.compare(b"1", b"1 2", "tokens")
    assert ok is False and "thừa" in msg


def test_exact_trailing_newline():
    assert checker.compare(b"a\n", b"a", "exact")[0] is True
    assert checker.compare(b"a \nb\n\n", b"a\nb", "exact")[0] is True
    assert checker.compare(b"a b", b"a  b", "exact")[0] is False
    assert checker.compare(b"a\r\nb", b"a\nb", "exact")[0] is True


def test_float_tolerance():
    assert checker.compare(b"1.0 x", b"1.0000001 x", "float:1e-6")[0] is True
    assert checker.compare(b"1.0", b"1.001", "float:1e-6")[0] is False
    assert checker.compare(b"1e9", b"1000000000.0005", "float:1e-6")[0] is True  # sai số tương đối
    assert checker.compare(b"abc", b"abd", "float:1e-6")[0] is False


def test_custom_checker(tmp_path):
    chk = tmp_path / "checker.py"
    chk.write_text(
        "import sys\n"
        "inp, exp, got = (open(f).read().split() for f in sys.argv[1:4])\n"
        "ok = sorted(exp) == sorted(got)\n"
        "print('ok' if ok else 'sai hoán vị')\n"
        "sys.exit(0 if ok else 1)\n")
    i = tmp_path / "1.in"; i.write_text("3")
    e = tmp_path / "1.out"; e.write_text("1 2 3")
    assert checker.run_custom(chk, i, e, b"3 1 2") == (True, "ok")
    assert checker.run_custom(chk, i, e, b"3 1 1") == (False, "sai hoán vị")


def test_check_dispatch(tmp_lib):
    p = problem.create(tmp_lib, "p", "P", "pasted", checker="exact")
    (p.dir / "tests" / "1.in").write_text("x")
    (p.dir / "tests" / "1.out").write_text("a b")
    case = p.tests()[0]
    assert checker.check(p, case, b"a  b")[0] is False
    p.checker = "tokens"
    assert checker.check(p, case, b"a  b")[0] is True
