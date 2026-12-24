import os
import sys
import time

import pytest

from cp_judge import runner


def cpp(tmp_path, body: str, name: str = "a.cpp"):
    f = tmp_path / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("#include <bits/stdc++.h>\n#include <unistd.h>\nusing namespace std;\n" + body)
    c = runner.compile_source(f)
    assert c.ok, c.log
    return c


def test_compile_ok_and_cached(tmp_lib, tmp_path):
    c1 = cpp(tmp_path, "int main(){}")
    exe = c1.argv[0]
    m1 = os.stat(exe).st_mtime_ns
    time.sleep(0.05)
    c2 = runner.compile_source(tmp_path / "a.cpp")
    assert c2.argv == c1.argv
    assert os.stat(exe).st_mtime_ns == m1


def test_compile_error_log(tmp_lib, tmp_path):
    f = tmp_path / "bad.cpp"
    f.write_text("int main(){ return x; }")
    c = runner.compile_source(f)
    assert c.ok is False
    assert "error" in c.log


def test_python_source(tmp_lib, tmp_path):
    f = tmp_path / "b.py"
    f.write_text("print(sum(map(int, input().split())))")
    c = runner.compile_source(f)
    assert c.ok and c.argv[-1] == str(f)
    r = runner.run(c.argv, b"1 2\n", 2000, 256)
    assert r.status == "ok" and r.stdout == b"3\n"


def test_run_echo(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){int a,b;cin>>a>>b;cout<<a+b<<'\\n';}")
    r = runner.run(c.argv, b"1 2\n", 1000, 256)
    assert r.status == "ok"
    assert r.stdout == b"3\n"
    assert r.exit_code == 0


def test_tle(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){volatile int x=0; while(1) x++;}")
    t = time.monotonic()
    r = runner.run(c.argv, b"", 300, 256)
    assert r.status == "tle"
    assert time.monotonic() - t < 2


@pytest.mark.skipif(sys.platform != "win32", reason="Job Object của Windows")
def test_tle_kills_children_windows(tmp_lib, tmp_path):
    import ctypes
    c = cpp(tmp_path, "#include <process.h>\nint main(int n, char** a){ if(n>1){ cout << _getpid() << endl; while(1); }"
                      "_spawnl(_P_NOWAIT, a[0], a[0], \"x\", NULL); while(1); }")
    r = runner.run(c.argv, b"", 2000, 256)
    assert r.status == "tle" and int(r.stdout) > 0
    time.sleep(0.2)
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x100000, False, int(r.stdout))        # SYNCHRONIZE
    assert not h or k.WaitForSingleObject(h, 0) == 0         # không còn, hoặc đã kết thúc


@pytest.mark.skipif(sys.platform == "win32", reason="fork / process group")
def test_tle_kills_children(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ fork(); volatile int x=0; while(1) x++; }")
    r = runner.run(c.argv, b"", 300, 256)
    assert r.status == "tle"
    time.sleep(0.1)
    with pytest.raises(ProcessLookupError):
        os.killpg(r.pgid, 0)


def test_re_exit_code(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ return 3; }")
    r = runner.run(c.argv, b"", 1000, 256)
    assert r.status == "re" and r.exit_code == 3


def test_re_segv(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ volatile int* p = nullptr; *p = 1; }")
    r = runner.run(c.argv, b"", 1000, 256)
    assert r.status == "re"
    assert r.signal == 11 or (sys.platform == "win32" and r.exit_code & 0xFFFFFFFF == 0xC0000005)


def test_mle(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ size_t n = 512u<<20; volatile char* p = new char[n];"
                      "for (size_t i = 0; i < n; i += 4096) p[i] = 1; cout << (int)p[12345]; }")
    r = runner.run(c.argv, b"", 2000, 256)
    assert r.status == "mle", r


def test_deep_recursion_ok(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int f(int n){ volatile int pad[8]; pad[0]=n; return n? f(n-1)+pad[0]%2 : 0; }"
                      "int main(){ cout << f(1000000); }")
    r = runner.run(c.argv, b"", 3000, 256)
    assert r.status == "ok", r


def test_output_flood(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ while(1) cout << \"xxxxxxxxxxxxxxxx\"; }")
    t = time.monotonic()
    r = runner.run(c.argv, b"", 2000, 256)
    assert r.truncated is True
    assert len(r.stdout) <= 64 << 20
    assert time.monotonic() - t < 5


def test_unicode_path(tmp_lib, tmp_path):
    c = cpp(tmp_path / "thư mục", "int main(){ cout << 42; }", name="Đổi tiền.cpp")
    r = runner.run(c.argv, b"", 1000, 256)
    assert r.stdout == b"42"


def test_large_input_no_deadlock(tmp_lib, tmp_path):
    c = cpp(tmp_path, "int main(){ long long s=0,x; while(cin>>x) s+=x; cout<<s; }")
    data = b"1 " * 3_000_000
    r = runner.run(c.argv, data, 5000, 256)
    assert r.status == "ok" and r.stdout == b"3000000"
