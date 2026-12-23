import ctypes
import hashlib
import json
import os
import sys
import threading
import time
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
    return k


class _PBI(ctypes.Structure):
    _fields_ = [("ExitStatus", ctypes.c_long), ("PebBaseAddress", ctypes.c_void_p),
                ("AffinityMask", ctypes.c_void_p), ("BasePriority", ctypes.c_void_p),
                ("UniqueProcessId", ctypes.c_void_p),
                ("InheritedFromUniqueProcessId", ctypes.c_void_p)]


_WATCH = {"started": False}


def _parent_name():
    try:
        ntdll = ctypes.WinDLL("ntdll")
        k = _k32()
        ntdll.NtQueryInformationProcess.argtypes = [
            wintypes.HANDLE, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
        ntdll.NtQueryInformationProcess.restype = ctypes.c_long
        pbi = _PBI()
        ret = ctypes.c_ulong(0)
        st = ntdll.NtQueryInformationProcess(k.GetCurrentProcess(), 0, ctypes.byref(pbi),
                                             ctypes.sizeof(pbi), ctypes.byref(ret))
        if st != 0 or not pbi.InheritedFromUniqueProcessId:
            return ""
        ppid = int(pbi.InheritedFromUniqueProcessId)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        h = k.OpenProcess(0x1000, False, ppid)
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value or "").lower()
        finally:
            k.CloseHandle(h)
    except Exception:
        pass
    return ""


def _watch_loop(exit_code):
    while True:
        time.sleep(2.5)
        try:
            if _debugger_details() or _debugger_windows() or _peb_flags() or _bad_processes():
                os._exit(exit_code)
        except Exception:
            pass


def _start_watch(exit_code):
    if _WATCH["started"]:
        return
    _WATCH["started"] = True
    threading.Thread(target=_watch_loop, args=(exit_code,), daemon=True, name="ZstrapGuard").start()


def _harden_thread():
    try:
        ntdll = ctypes.WinDLL("ntdll")
        k = _k32()
        k.GetCurrentThread.restype = wintypes.HANDLE
        k.GetCurrentThread.argtypes = []
        ntdll.NtSetInformationThread.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        ntdll.NtSetInformationThread.restype = ctypes.c_long
        ntdll.NtSetInformationThread(k.GetCurrentThread(), 0x11, None, 0)
    except Exception:
        pass


def _peb_flags():
    hit = []
    if not _IS_WIN:
        return hit
    try:
        ntdll = ctypes.WinDLL("ntdll")
        k = _k32()
        ntdll.NtQueryInformationProcess.argtypes = [
            wintypes.HANDLE, ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
        ntdll.NtQueryInformationProcess.restype = ctypes.c_long
        pbi = _PBI()
        ret = ctypes.c_ulong(0)
        st = ntdll.NtQueryInformationProcess(k.GetCurrentProcess(), 0, ctypes.byref(pbi),
                                             ctypes.sizeof(pbi), ctypes.byref(ret))
        if st != 0 or not pbi.PebBaseAddress:
            return hit
        peb = int(pbi.PebBaseAddress)
        k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
        k.ReadProcessMemory.restype = wintypes.BOOL
        proc = k.GetCurrentProcess()
        one = ctypes.c_ubyte(0)
        got = ctypes.c_size_t(0)
        if k.ReadProcessMemory(proc, ctypes.c_void_p(peb + 2), ctypes.byref(one), 1, ctypes.byref(got)) and one.value:
            hit.append("PEB.BeingDebugged")
        four = ctypes.c_ulong(0)
        if k.ReadProcessMemory(proc, ctypes.c_void_p(peb + 0xBC), ctypes.byref(four), 4, ctypes.byref(got)):
            if four.value & 0x70:
                hit.append("PEB.NtGlobalFlag")
    except Exception:
        pass
    return hit


class _PE32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


_BAD_PROCS = (
    "x64dbg", "x32dbg", "ollydbg", "windbg", "dnspy", "de4dot", "scylla", "pestudio",
    "exeinfope", "reclass", "binaryninja", "ghidra", "ida64", "ida.exe", "ida.exe64",
)


def _bad_processes():
    hit = []
    if not _IS_WIN:
        return hit
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE32W)]
        k.Process32FirstW.restype = wintypes.BOOL
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE32W)]
        k.Process32NextW.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        snap = k.CreateToolhelp32Snapshot(0x00000002, 0)
        if not snap or snap == ctypes.c_void_p(-1).value:
            return hit
        try:
            pe = _PE32W()
            pe.dwSize = ctypes.sizeof(pe)
            ok = k.Process32FirstW(snap, ctypes.byref(pe))
            while ok:
                name = (pe.szExeFile or "").lower()
                for bad in _BAD_PROCS:
                    if name.startswith(bad) or name == bad:
                        hit.append(name)
                        break
                ok = k.Process32NextW(snap, ctypes.byref(pe))
        finally:
            k.CloseHandle(snap)
    except Exception:
        pass
    return hit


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
    "ida free", "ghidra", "process hacker", "system informer",
    "pestudio", "exeinfope", "resource hacker", "scylla", "reclass", "binary ninja",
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
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD

        def cb(hwnd, _lp):
            try:
                if not u.IsWindowVisible(hwnd):
                    return True
                pid = wintypes.DWORD(0)
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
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
    "zxoos_logo.ico": "0971acb0380b8293b471c386f29e6d13b74276db7f8373c872746afb28dc2a86",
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
    _harden_thread()
    hits = _debugger_details() + _debugger_windows() + _peb_flags() + _bad_processes()
    par = _parent_name()
    if par:
        for bad in _BAD_PROCS:
            if par.startswith(bad):
                hits.append("parent:" + par)
                break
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
        _start_watch(exit_code)


def guarded():
    if not compiled_mode():
        return
    guard()
