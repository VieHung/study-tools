"""Biên dịch (có cache) và chạy chương trình với giới hạn thời gian, bộ nhớ, output."""
from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .config import Settings, data_dir
from .proc import NO_WINDOW, WIN, python_argv, python_env, replace_file

CHUNK = 1 << 16
NO_GXX = ("Không thấy trình biên dịch g++ trong PATH.\n"
          + ("Windows: cài MinGW-w64, vd: winget install BrechtSanders.WinLibs.POSIX.UCRT — rồi mở lại app." if WIN
             else "Ubuntu/Debian: sudo apt install g++"))
# Windows chỉ cho stack 1–2 MB (đặt lúc link) → đệ quy sâu sẽ chết; nới lên 256 MB như các judge.
LINK_FLAGS = ["-Wl,--stack,268435456"] if WIN else []
STDERR_LIMIT = 1 << 20


@dataclass
class Compiled:
    ok: bool
    argv: list[str]
    log: str


@dataclass
class RunResult:
    status: str  # ok | tle | mle | re
    time_ms: int
    stdout: bytes
    stderr: str
    exit_code: int | None
    signal: int | None
    truncated: bool
    pgid: int = 0     # = pid của tiến trình (trên Linux cũng là process group)
    peak_mb: int = 0


def compile_source(src: Path, flags: str | None = None) -> Compiled:
    src = Path(src)
    if src.suffix == ".py":
        return Compiled(True, [*python_argv(), str(src)], "")
    if flags is None:
        flags = Settings.load().cxx_flags
    try:
        code = src.read_bytes()
    except OSError as e:
        return Compiled(False, [], f"Không đọc được file {src}: {e}")
    key = hashlib.sha256(code + b"\0" + flags.encode()).hexdigest()
    cache = data_dir() / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    exe = cache / (key + (".exe" if WIN else ""))
    if exe.is_file():
        return Compiled(True, [str(exe)], "")
    tmp = cache / (f"{key}.{os.getpid()}.{threading.get_ident()}.tmp" + (".exe" if WIN else ""))
    try:
        # dùng đường dẫn đầy đủ: Windows tìm lệnh trong thư mục của app trước PATH
        p = _gxx([shutil.which("g++") or "g++", *shlex.split(flags), "-x", "c++"], src, code, tmp)
    except FileNotFoundError:
        return Compiled(False, [], NO_GXX)
    except subprocess.TimeoutExpired:
        tmp.unlink(missing_ok=True)
        return Compiled(False, [], "Biên dịch quá 120 giây.")
    log = p.stderr.decode("utf-8", "replace").replace("\r\n", "\n")[-20000:]
    if p.returncode != 0:
        tmp.unlink(missing_ok=True)
        return Compiled(False, [], log or f"g++ thoát với mã {p.returncode}")
    replace_file(tmp, exe)
    return Compiled(True, [str(exe)], log)


def _gxx(cmd: list[str], src: Path, code: bytes, out: Path) -> subprocess.CompletedProcess:
    if not WIN:
        return subprocess.run([*cmd, str(src), "-o", str(out)], capture_output=True, timeout=120)
    # MinGW không mở được đường dẫn có dấu tiếng Việt (vd C:\\Users\\Hùng): đưa code qua stdin, chạy trong thư mục
    # cache với tên file ASCII, và cho file tạm của gcc nằm luôn ở đó.
    inc = ["-I", str(src.parent)] if str(src.parent).isascii() else []
    p = subprocess.run([*cmd, *inc, "-", "-o", out.name, *LINK_FLAGS], input=code, capture_output=True, timeout=120,
                       cwd=out.parent, env={**os.environ, "TMP": ".", "TEMP": "."}, **NO_WINDOW)
    p.stderr = p.stderr.replace(b"<stdin>", src.name.encode("utf-8"))
    return p


def static_memory_mb(exe: str | Path) -> float:
    """Bộ nhớ tĩnh (≈ mảng toàn cục + code) mà file thực thi xin khi nạp, tính MB: tổng p_memsz của các segment
    PT_LOAD (ELF64) hoặc SizeOfImage (PE, Windows).

    Mảng toàn cục quá lớn làm chương trình chết ngay khi nạp (SIGSEGV, maxrss nhỏ, không có
    stderr) — trông như RE nhưng thực chất là vượt bộ nhớ. Trả về 0 nếu không đọc được."""
    import struct
    try:
        with open(exe, "rb") as f:
            hdr = f.read(64)
            if len(hdr) == 64 and hdr[:2] == b"MZ":
                f.seek(struct.unpack_from("<I", hdr, 0x3C)[0])
                pe = f.read(24 + 60)
                return struct.unpack_from("<I", pe, 24 + 56)[0] / (1 << 20) if pe[:4] == b"PE\0\0" else 0.0
            if len(hdr) < 64 or hdr[:4] != b"\x7fELF" or hdr[4] != 2:
                return 0.0
            end = "<" if hdr[5] == 1 else ">"
            phoff, = struct.unpack_from(end + "Q", hdr, 32)
            phentsize, phnum = struct.unpack_from(end + "HH", hdr, 54)
            f.seek(phoff)
            table = f.read(phentsize * phnum)
    except OSError:
        return 0.0
    total = 0
    for i in range(phnum):
        p_type, = struct.unpack_from(end + "I", table, i * phentsize)
        if p_type == 1:  # PT_LOAD
            total += struct.unpack_from(end + "Q", table, i * phentsize + 40)[0]
    return total / (1 << 20)


class _PosixProcess:
    """Tiến trình trong nhóm riêng, giới hạn bằng rlimit; đo bộ nhớ bằng wait4."""

    def __init__(self, argv: list[str], limit_bytes: int, cwd, env):
        import resource

        def limits():
            resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))
            resource.setrlimit(resource.RLIMIT_STACK, (limit_bytes, limit_bytes))
            # 1 (không phải 0): với core_pattern dạng pipe (apport), kernel bỏ qua limit 0
            # và giữ tiến trình ~1s để dump; giá trị 1 là giá trị đặc biệt "không dump".
            resource.setrlimit(resource.RLIMIT_CORE, (1, 1))

        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     start_new_session=True, preexec_fn=limits, cwd=cwd, env=env)

    def kill(self) -> None:
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)     # start_new_session → pgid == pid
        except (ProcessLookupError, PermissionError):
            pass

    def wait(self) -> tuple[int | None, int | None, int]:
        """→ (mã thoát, tín hiệu, đỉnh bộ nhớ byte)."""
        _, status, rusage = os.wait4(self.proc.pid, 0)
        self.proc.returncode = status                    # đã tự reap, tránh Popen reap lại
        code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else None
        return code, os.WTERMSIG(status) if os.WIFSIGNALED(status) else None, rusage.ru_maxrss * 1024

    def close(self) -> None:
        pass


def run(argv: list[str], stdin: bytes, time_limit_ms: int, memory_mb: int,
        output_limit_mb: int = 64, cwd: Path | None = None) -> RunResult:
    limit = memory_mb << 20
    if WIN:
        from .winjob import JobProcess as Process
    else:
        Process = _PosixProcess
    t0 = time.monotonic()
    box = Process(argv, limit, cwd, python_env() if argv[0] in python_argv() else None)
    proc = box.proc
    out_cap = output_limit_mb << 20
    out = bytearray()
    err = bytearray()
    state = {"truncated": False, "timed_out": False}

    def feed():
        try:
            if stdin:
                proc.stdin.write(stdin)
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    def drain(stream, buf: bytearray, cap: int, is_stdout: bool):
        while True:
            chunk = stream.read1(CHUNK) if hasattr(stream, "read1") else stream.read(CHUNK)
            if not chunk:
                break
            room = cap - len(buf)
            if room > 0:
                buf += chunk[:room]
            if len(chunk) > room and is_stdout:
                state["truncated"] = True
                box.kill()
                break

    threads = [threading.Thread(target=feed, daemon=True),
               threading.Thread(target=drain, args=(proc.stdout, out, out_cap, True), daemon=True),
               threading.Thread(target=drain, args=(proc.stderr, err, STDERR_LIMIT, False),
                                daemon=True)]
    for t in threads:
        t.start()

    def on_timeout():
        state["timed_out"] = True
        box.kill()

    timer = threading.Timer(time_limit_ms / 1000 + 0.05, on_timeout)
    timer.start()
    code, sig, peak = box.wait()
    elapsed_ms = int((time.monotonic() - t0) * 1000)
    timer.cancel()
    box.kill()  # dọn các tiến trình con còn sót
    for t in threads:
        t.join(timeout=2)
    for s in (proc.stdout, proc.stderr):
        try:
            s.close()
        except OSError:
            pass

    box.close()

    stderr = err.decode("utf-8", "replace")
    abnormal = sig is not None or code != 0
    if state["truncated"]:
        st = "ok"
    elif state["timed_out"] or elapsed_ms > time_limit_ms:
        st = "tle"
    elif abnormal and ("bad_alloc" in stderr or "MemoryError" in stderr or peak >= 0.9 * limit):
        st = "mle"
    elif abnormal:
        st = "re"
    else:
        st = "ok"
    # Windows: stdout ở chế độ text đổi \n thành \r\n → trả về như trên các judge
    data = bytes(out).replace(b"\r\n", b"\n") if WIN else bytes(out)
    return RunResult(st, elapsed_ms, data, stderr, code, sig, state["truncated"], proc.pid, peak >> 20)
