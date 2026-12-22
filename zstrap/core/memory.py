# -*- coding: utf-8 -*-
"""Win32 process memory access, module lookup and Roblox process detection."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .flags import (
    MIN_MODULE_SIZE,
)


# Win32 memory API for live injection
_IS_WIN = os.name == "nt"
if _IS_WIN:
    try:
        _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _ntdll = ctypes.WinDLL("ntdll")
        _u32 = ctypes.WinDLL("user32", use_last_error=True)
    except OSError:
        _k32 = _ntdll = _u32 = None
else:
    _k32 = _ntdll = _u32 = None


class _MEMORY_BASIC_INFORMATION(ctypes.Structure):
    if _IS_WIN:
        _fields_ = [("BaseAddress", ctypes.c_void_p), ("AllocationBase", ctypes.c_void_p),
                    ("AllocationProtect", wintypes.DWORD), ("PartitionId", wintypes.WORD),
                    ("RegionSize", ctypes.c_size_t), ("State", wintypes.DWORD),
                    ("Protect", wintypes.DWORD), ("Type", wintypes.DWORD)]


class _MODULEENTRY32W(ctypes.Structure):
    if _IS_WIN:
        _fields_ = [("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
                    ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", ctypes.c_void_p),
                    ("modBaseSize", wintypes.DWORD), ("hModule", wintypes.HMODULE),
                    ("szModule", wintypes.WCHAR * 256), ("szExePath", wintypes.WCHAR * 260)]


if _IS_WIN and _k32 and _ntdll:
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _k32.Module32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MODULEENTRY32W)]
    _k32.Module32FirstW.restype = wintypes.BOOL
    _k32.Module32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MODULEENTRY32W)]
    _k32.Module32NextW.restype = wintypes.BOOL
    _k32.VirtualQueryEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p,
                                    ctypes.POINTER(_MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
    _k32.VirtualQueryEx.restype = ctypes.c_size_t
    _k32.VirtualProtectEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
                                      wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    _k32.VirtualProtectEx.restype = wintypes.BOOL
    _k32.WriteProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    _k32.WriteProcessMemory.restype = wintypes.BOOL
    _k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
    _k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _ntdll.NtReadVirtualMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    _ntdll.NtReadVirtualMemory.restype = ctypes.c_long
    _ntdll.NtWriteVirtualMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                            ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
    _ntdll.NtWriteVirtualMemory.restype = ctypes.c_long
    _k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    _k32.Process32FirstW.restype = wintypes.BOOL
    _k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    _k32.Process32NextW.restype = wintypes.BOOL
    _k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _u32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
    _u32.EnumWindows.restype = wintypes.BOOL
    _u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _u32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _u32.IsWindowVisible.argtypes = [wintypes.HWND]
    _u32.IsWindowVisible.restype = wintypes.BOOL
    _u32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]
    _u32.GetWindowRect.restype = wintypes.BOOL
_INVALID_HANDLE = ctypes.c_void_p(-1).value if ctypes.sizeof(ctypes.c_void_p) == 8 else 0xFFFFFFFF


def _proc_image_path(pid):
    if not (_IS_WIN and _k32):
        return ""
    h = _k32.OpenProcess(0x1000, False, int(pid))
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        _k32.CloseHandle(h)


def running_build_string(pid):
    """version-xxxx folder name of the RUNNING process (not the newest build on disk)."""
    if not pid:
        return "unknown"
    p = _proc_image_path(pid)
    if not p:
        return "unknown"
    return os.path.basename(os.path.dirname(p)) or "unknown"


def _module_info(pid, name="RobloxPlayerBeta.exe"):
    if not (_IS_WIN and _k32):
        return 0, 0
    snap = _k32.CreateToolhelp32Snapshot(0x18, int(pid))    # SNAPMODULE | SNAPMODULE32
    if not snap or snap == _INVALID_HANDLE:
        return 0, 0
    try:
        me = _MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(me)
        base, size = 0, 0
        ok = _k32.Module32FirstW(snap, ctypes.byref(me))
        while ok:
            if me.szModule.lower() == name.lower():
                base, size = int(me.modBaseAddr or 0), int(me.modBaseSize or 0)
                break
            ok = _k32.Module32NextW(snap, ctypes.byref(me))
        return base, size
    finally:
        _k32.CloseHandle(snap)


class LiveMemory:
    """Short-lived handle to the Roblox process. Closed after every pass to stay unobtrusive."""

    def __init__(self, pid):
        self.pid = int(pid)
        self.h = None
        self.base = 0
        self.size = 0
        self.err = 0
        if not (_IS_WIN and _k32 and _ntdll):
            return
        # 0x38 (VM_OPERATION|VM_READ|VM_WRITE) first; add QUERY_LIMITED / QUERY_INFORMATION fallbacks.
        for access in (0x0038, 0x0038 | 0x1000, 0x0438):
            h = _k32.OpenProcess(access, False, self.pid)
            if h:
                self.h = h
                break
        if not self.h:
            self.err = ctypes.get_last_error()
            return
        self.base, self.size = _module_info(self.pid, "RobloxPlayerBeta.exe")

    def ok(self):
        return bool(self.h and self.base and self.size and self.size >= MIN_MODULE_SIZE)

    def close(self):
        if self.h and _k32:
            _k32.CloseHandle(self.h)
        self.h = None

    def mbi(self, addr):
        if not self.h:
            return None
        mbi = _MEMORY_BASIC_INFORMATION()
        if not _k32.VirtualQueryEx(self.h, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)):
            return None
        return {"base": mbi.BaseAddress or 0, "alloc_base": mbi.AllocationBase or 0,
                "size": int(mbi.RegionSize), "state": int(mbi.State),
                "protect": int(mbi.Protect), "type": int(mbi.Type)}

    def read(self, addr, size):
        if not self.h:
            return None
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t(0)
        st = _ntdll.NtReadVirtualMemory(self.h, ctypes.c_void_p(addr), buf, ctypes.c_size_t(size),
                                        ctypes.byref(got))
        if st == 0 and got.value == size:
            return buf.raw[:size]
        return None

    def write(self, addr, data):
        """Write into a page that is ALREADY writable. Never flips protection.

        VirtualProtectEx on the Roblox image is what crashed clients: it flips a
        section to writable while the game threads are reading it, and leaves the
        page state different from what the integrity check expects. So the rule
        here is simple - committed, writable, inside one region, NtWrite only.
        Everything else is refused and stays JSON-only.
        """
        if not self.h:
            return False, "No process handle"
        size = len(data)
        info = self.mbi(addr)
        if info is None or info["state"] != 0x1000:        # MEM_COMMIT
            return False, "STALE_ADDR"
        if addr < info["base"] or addr + size > info["base"] + info["size"]:
            return False, "CROSS_REGION"
        prot = info["protect"]
        base_prot = prot & 0xFF
        if base_prot == 0x01 or (prot & 0x100):             # PAGE_NOACCESS / PAGE_GUARD
            return False, "NOACCESS"
        if base_prot not in (0x04, 0x08):                   # PAGE_READWRITE / PAGE_WRITECOPY only
            return False, "JSON_ONLY|read-only section"
        buf = ctypes.create_string_buffer(data, size)
        got = ctypes.c_size_t(0)
        st = _ntdll.NtWriteVirtualMemory(self.h, ctypes.c_void_p(addr), buf, ctypes.c_size_t(size),
                                         ctypes.byref(got))
        if st == 0 and got.value == size:
            return True, "OK|NtWrite"
        return False, "Write refused (0x%08X)" % (st & 0xFFFFFFFF)



# ------------------------------------------------------------------ process detection
class _PE32(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def find_roblox_pids():
    """All running RobloxPlayerBeta.exe PIDs."""
    if not (_IS_WIN and _k32):
        return []
    out = []
    try:
        snap = _k32.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return []
        try:
            pe = _PE32()
            pe.dwSize = ctypes.sizeof(_PE32)
            if not _k32.Process32FirstW(snap, ctypes.byref(pe)):
                return []
            while True:
                if pe.szExeFile.lower() == "robloxplayerbeta.exe" and pe.th32ProcessID:
                    out.append(int(pe.th32ProcessID))
                if not _k32.Process32NextW(snap, ctypes.byref(pe)):
                    break
        finally:
            _k32.CloseHandle(snap)
    except Exception:
        pass
    return out


def find_roblox_pid():
    """PID of a running RobloxPlayerBeta.exe, or 0."""
    pids = find_roblox_pids()
    return pids[0] if pids else 0



def roblox_window_rect(pid):
    """Screen rect of the largest visible Roblox window belonging to pid (or any pid in a list)."""
    if not (_IS_WIN and _u32 and pid):
        return None
    wanted = set(pid) if isinstance(pid, (list, tuple, set)) else {pid}
    found = []
    EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        try:
            p = wintypes.DWORD(0)
            _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value in wanted and _u32.IsWindowVisible(hwnd):
                rc = wintypes.RECT()
                if _u32.GetWindowRect(hwnd, ctypes.byref(rc)):
                    if rc.right - rc.left > 200 and rc.bottom - rc.top > 200:
                        found.append((rc.left, rc.top, rc.right, rc.bottom))
        except Exception:
            pass
        return True

    try:
        _u32.EnumWindows(EnumProc(cb), 0)
    except Exception:
        return None
    if not found:
        return None
    return max(found, key=lambda r: (r[2] - r[0]) * (r[3] - r[1]))
