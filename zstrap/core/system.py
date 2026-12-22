# -*- coding: utf-8 -*-
"""Launch arguments, single-instance mutex, process and file helpers."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    VER_RE,
    log,
)


class NamedMutex:
    """Only one launch/update at a time. Must be released by the thread that took it."""
    def __init__(self, name):
        self.name = "ZXOStrap-" + name
        self.h = None

    def acquire(self, timeout_ms=120000):
        if os.name != "nt":
            return True
        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.c_void_p
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.h = k.CreateMutexW(None, 0, self.name)
        if not self.h:
            return True
        return k.WaitForSingleObject(self.h, timeout_ms) in (0, 0x80)   # WAIT_OBJECT_0 / WAIT_ABANDONED

    def release(self):
        if os.name != "nt" or not self.h:
            return
        k = ctypes.windll.kernel32
        k.ReleaseMutex.argtypes = [ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        k.ReleaseMutex(self.h)
        k.CloseHandle(self.h)
        self.h = None


def pid_alive(pid):
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x1000, 0, pid)    # PROCESS_QUERY_LIMITED_INFORMATION; closed right away (Byfron dislikes long-held handles)
    if not h:
        return False
    code = ctypes.c_ulong()
    ok = k.GetExitCodeProcess(h, ctypes.byref(code))
    k.CloseHandle(h)
    return bool(ok) and code.value == 259     # STILL_ACTIVE


def kill_pid(pid):
    try:
        subprocess.run(["taskkill", "/PID", str(int(pid)), "/F"], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


def _clear_ro(path):
    try:
        if os.path.exists(path):
            os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _self_command(*args):
    """Command line that re-runs this program (used for the watcher and the protocol handler)."""
    if getattr(sys, "frozen", False):
        return [sys.executable] + list(args)
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    exe = pyw if os.path.exists(pyw) else sys.executable
    return [exe, os.path.abspath(sys.argv[0])] + list(args)


# ------------------------------------------------------------------ launch arguments
class LaunchSettings:
    """Launch arguments: roblox-player URI, version-xxx, and -flag [data] arguments."""
    def __init__(self, argv):
        self.flags = {}
        self.uri = None
        self.version = None
        i = 0
        if argv:
            a = argv[0]
            if a.lower().startswith(("roblox:", "roblox-player:")):
                self.uri, i = a, 1
            elif a.startswith("version-"):
                self.version, i = a, 1
        while i < len(argv):
            a = argv[i]
            i += 1
            if not a.startswith("-"):
                log("Invalid argument: %s" % a)
                continue
            name = a.lstrip("-").lower()
            if name in ("preferences", "settings"):
                name = "menu"
            data = None
            if i < len(argv) and not argv[i].startswith("-"):
                data, i = argv[i], i + 1
            self.flags.setdefault(name, data)
        v = self.flags.get("version")
        if v and VER_RE.match(v):
            self.version = v
        p = self.flags.get("player")
        if p and p.lower().startswith(("roblox:", "roblox-player:")):
            self.uri = p

    def active(self, name):
        return name in self.flags

    def data(self, name):
        return self.flags.get(name)
