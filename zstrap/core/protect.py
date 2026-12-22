import ctypes
import hashlib
import json
import os
import sys
from ctypes import wintypes

_IS_WIN = os.name == "nt"


def compiled_mode():
    if getattr(sys, "frozen", False):
        return True
    try:
        import __main__
        return "__compiled__" in vars(__main__)
    except Exception:
        return False


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetCurrentProcess.argtypes = []
    k.IsDebuggerPresent.restype = wintypes.BOOL
    k.IsDebuggerPresent.argtypes = []
    k.CheckRemoteDebuggerPresent.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
    k.CheckRemoteDebuggerPresent.restype = wintypes.BOOL
    k.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    k.GetWindowThreadProcessId.restype = wintypes.DWORD
    return k


def _debugger_details():
    hit = []
    if not _IS_WIN:
        return hit
    try:
        k = _k32()
        proc = k.GetCurrentProcess()
        if k.IsDebuggerPresent():
            hit.append("IsDebuggerPresent")
        flag = wintypes.BOOL(0)
        if k.CheckRemoteDebuggerPresent(proc, ctypes.byref(flag)) and flag.value:
            hit.append("CheckRemoteDebuggerPresent")
        try:
            ntdll = ctypes.WinDLL("ntdll")
            ntdll.NtQueryInformationProcess.argtypes = [
                wintypes.HANDLE, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
            ntdll.NtQueryInformationProcess.restype = ctypes.c_long
            buf = ctypes.c_void_p(0)
            ret = ctypes.c_ulong(0)
            st = ntdll.NtQueryInformationProcess(proc, 7, ctypes.byref(buf), ctypes.sizeof(buf), ctypes.byref(ret))
            if st == 0 and buf.value:
                hit.append("DebugPort")
            buf = ctypes.c_void_p(0)
            st = ntdll.NtQueryInformationProcess(proc, 0x1E, ctypes.byref(buf), ctypes.sizeof(buf), ctypes.byref(ret))
            if st == 0 and buf.value:
                hit.append("DebugObject")
            buf = ctypes.c_void_p(0)
            st = ntdll.NtQueryInformationProcess(proc, 0x1F, ctypes.byref(buf), ctypes.sizeof(buf), ctypes.byref(ret))
            if st == 0 and not buf.value:
                hit.append("DebugFlags")
        except Exception:
            pass
    except Exception:
        pass
    return hit


_BAD_TITLES = (
    "x64dbg", "x32dbg", "ollydbg", "windbg", "dnspy", "de4dot", "ida pro",
    "ida free", "ghidra", "process hacker", "system informer", "cheat engine",
    "pestudio", "exeinfope", "resource hacker", "scylla", "reclass", "binary ninja",
    "procmon", "procexp", "fiddler",
)


def _debugger_windows():
    hit = []
    if not _IS_WIN:
        return hit
    try:
        u = ctypes.WinDLL("user32", use_last_error=True)
        k = _k32()
        me = os.getpid()
        EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.restype = ctypes.c_int
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int

        def cb(hwnd, _lp):
            try:
                if not u.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD(0)
                k.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == me:
                    return True
                buf = ctypes.create_unicode_buffer(256)
                u.GetWindowTextW(hwnd, buf, 256)
                title = (buf.value or "").strip().lower()
                if title:
                    for bad in _BAD_TITLES:
                        if bad in title:
                            hit.append(bad)
                            return False
                cls = ctypes.create_unicode_buffer(128)
                u.GetClassNameW(hwnd, cls, 128)
                if (cls.value or "").lower() in ("ollydbg", "windbgframeclass"):
                    hit.append(cls.value)
                    return False
            except Exception:
                pass
            return True

        u.EnumWindows(EnumProc(cb), 0)
    except Exception:
        pass
    return hit


_RES_DIGESTS = {
    "zxo_prefix_map.json": "a2010f38a9fd70d0f579515304217bbc1b1f0da5ae129229e53f684923175772",
    "zxoos_logo.ico": "c60b1e774445b89b7c4549d30c0279ef6184b013b35479800901a01e3d09fe5a",
}


def _check_resources():
    from .config import _resource_path
    bad = []
    for name, want in _RES_DIGESTS.items():
        try:
            path = _resource_path(name)
            if not path or not os.path.isfile(path):
                bad.append(name + ":missing")
                continue
            h = hashlib.sha256()
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            if h.hexdigest() != want:
                bad.append(name + ":tampered")
        except Exception:
            bad.append(name + ":error")
    return bad


def guard(exit_code=1):
    if not _IS_WIN:
        return
    hits = _debugger_details() + _debugger_windows()
    if hits:
        try:
            os._exit(exit_code)
        except Exception:
            sys.exit(exit_code)
    if compiled_mode():
        if _check_resources():
            try:
                os._exit(exit_code)
            except Exception:
                sys.exit(exit_code)


def guarded():
    if not compiled_mode():
        return
    guard()
