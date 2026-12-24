"""Windows: chạy tiến trình trong Job Object — giới hạn bộ nhớ, đo đỉnh bộ nhớ, giết cả cây tiến trình."""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

CREATE_SUSPENDED = 0x00000004
_EXTENDED_LIMIT_INFO = 9
_PROCESS_MEMORY, _JOB_MEMORY = 0x100, 0x200
_DIE_ON_UNHANDLED, _KILL_ON_CLOSE = 0x400, 0x2000


class _Basic(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD)]


class _Extended(ctypes.Structure):
    _fields_ = [("Basic", _Basic), ("IoInfo", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t)]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_ntdll = ctypes.WinDLL("ntdll")
_k32.CreateJobObjectW.restype = wintypes.HANDLE
_k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
_k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_k32.QueryInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                           ctypes.c_void_p]
_k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]


def _check(ok) -> None:
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())


class JobProcess:
    def __init__(self, argv: list[str], limit_bytes: int, cwd, env):
        self._job = _k32.CreateJobObjectW(None, None)
        _check(self._job)
        info = _Extended()
        info.Basic.LimitFlags = _PROCESS_MEMORY | _JOB_MEMORY | _DIE_ON_UNHANDLED | _KILL_ON_CLOSE
        info.ProcessMemoryLimit = info.JobMemoryLimit = limit_bytes
        _check(_k32.SetInformationJobObject(self._job, _EXTENDED_LIMIT_INFO, ctypes.byref(info), ctypes.sizeof(info)))
        # tạo ở trạng thái treo → cho vào job → chạy tiếp: tiến trình con không thể thoát khỏi job
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     cwd=cwd, env=env, creationflags=CREATE_SUSPENDED | subprocess.CREATE_NO_WINDOW)
        handle = int(self.proc._handle)
        try:
            _check(_k32.AssignProcessToJobObject(self._job, handle))
        except OSError:
            self.proc.kill()
            raise
        _ntdll.NtResumeProcess(handle)

    def kill(self) -> None:
        if self._job:
            _k32.TerminateJobObject(self._job, 1)

    def wait(self) -> tuple[int | None, int | None, int]:
        """→ (mã thoát, tín hiệu (luôn None), đỉnh bộ nhớ của một tiến trình, byte)."""
        code = self.proc.wait()
        info = _Extended()
        ok = _k32.QueryInformationJobObject(self._job, _EXTENDED_LIMIT_INFO, ctypes.byref(info),
                                            ctypes.sizeof(info), None)
        return code, None, int(info.PeakProcessMemoryUsed) if ok else 0

    def close(self) -> None:
        job, self._job = self._job, None
        if job:
            _k32.CloseHandle(job)
