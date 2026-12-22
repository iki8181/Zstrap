# -*- coding: utf-8 -*-
"""Protocol registration, target resolution and prepare_and_launch."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    CHANNEL_RE,
    DEFAULT_CHANNEL,
    ROBLOX_LOGS,
    VER_RE,
    load_state,
    log,
    save_settings,
)

from .deploy import (
    InvalidChannel,
    cleanup_old,
    fetch_manifest,
    get_client_version,
    init_connectivity,
    install_version,
    is_installed,
    version_dir,
)

from .system import (
    NamedMutex,
    _self_command,
)

from .mods import (
    apply_emoji,
    apply_mods,
)

from .flags import (
    build_flags,
)

from .offsets import (
    get_zstrap_build,
)

from .injector import (
    start_live_injector,
)


# ------------------------------------------------------------------ protocol handler
PROTOCOLS = ("roblox", "roblox-player")


def player_command_line():
    return " ".join('"%s"' % p for p in _self_command()) + ' "%1"'


def _reg_cmd_path(proto):
    return r"Software\Classes\%s\shell\open\command" % proto


def get_handler(proto="roblox-player"):
    import winreg
    for root, path in ((winreg.HKEY_CURRENT_USER, _reg_cmd_path(proto)),
                       (winreg.HKEY_CLASSES_ROOT, r"%s\shell\open\command" % proto)):
        try:
            with winreg.OpenKey(root, path) as k:
                return winreg.QueryValueEx(k, "")[0]
        except OSError:
            continue
    return ""


def register_protocols(s):
    import winreg
    mine = player_command_line()
    prev = s.setdefault("prev_handlers", {})
    for proto in PROTOCOLS:
        cur = get_handler(proto)
        if cur and cur != mine and proto not in prev:
            prev[proto] = cur
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\%s" % proto) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL: Roblox Protocol")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _reg_cmd_path(proto)) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, mine)


def unregister_protocols(s):
    import winreg
    prev = s.get("prev_handlers", {})
    for proto in PROTOCOLS:
        old = prev.get(proto)
        if old:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _reg_cmd_path(proto)) as k:
                winreg.SetValueEx(k, "", 0, winreg.REG_SZ, old)
        else:
            for p in (_reg_cmd_path(proto), r"Software\Classes\%s\shell\open" % proto,
                      r"Software\Classes\%s\shell" % proto, r"Software\Classes\%s" % proto):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, p)
                except OSError:
                    pass
    s["prev_handlers"] = {}


def set_default_launcher(s, on):
    if on:
        register_protocols(s)
    else:
        unregister_protocols(s)


# ------------------------------------------------------------------ launch
def wait_new_log(before, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        try:
            for fn in os.listdir(ROBLOX_LOGS):
                if fn.endswith(".log") and fn not in before:
                    return os.path.join(ROBLOX_LOGS, fn)
        except OSError:
            pass
        time.sleep(0.25)
    return None


def start_integrations(s):
    autoclose = []
    for it in s.get("integrations", []):
        loc = it.get("location", "")
        if not loc or not os.path.isfile(loc):
            continue
        try:
            p = subprocess.Popen('"%s" %s' % (loc, it.get("args", "")), cwd=os.path.dirname(loc), shell=True)
            log("integration started: %s" % it.get("name", loc))
            if it.get("autoclose"):
                autoclose.append(p.pid)
        except Exception as e:
            log("integration %s failed: %s" % (it.get("name", loc), e))
    return autoclose


def resolve_target(s, ls):
    """Decide channel + version for this launch. Returns (version, channel)."""
    channel = s.get("channel", DEFAULT_CHANNEL)
    if ls is not None:
        c = ls.data("channel")
        m = re.search(r"channel:([a-zA-Z0-9_-]+)", ls.uri or "", re.I)
        if c and CHANNEL_RE.match(c):
            channel = c.lower()
        elif m:
            channel = m.group(1).lower()
    if ls is not None and ls.version:
        return ls.version, channel
    # "zstrap" mode tracks the public release: a new Roblox version is fetched and
    # modified on launch, and offsets are dumped from the client once it is running.
    if s.get("version_mode") == "custom" and VER_RE.match(str(s.get("custom_version", "")).strip()):
        return s["custom_version"].strip(), channel
    try:
        return get_client_version(channel)[0], channel
    except InvalidChannel:
        log("channel %s is invalid, using %s" % (channel, DEFAULT_CHANNEL))
        return get_client_version(DEFAULT_CHANNEL)[0], DEFAULT_CHANNEL


LAST_LAUNCH_PID = 0


def _sync_offsets_when_ready(pid):
    """Dump offsets for the build that just started, once its build string is readable."""
    try:
        from .memory import running_build_string
        from .offsets import sync_offsets
        from .system import pid_alive
        for _ in range(120):
            if not pid_alive(pid):
                return
            build = running_build_string(pid)
            if build and build != "unknown":
                st = sync_offsets(pid)
                log("offsets for %s: %s (%d flags)" % (
                    build, st.build if st else None, len(st.flags) if st else 0))
                return
            time.sleep(1.5)
    except Exception as e:
        log("post-launch offsets sync failed: %s" % e)


def prepare_and_launch(s, ls=None, progress=lambda pct, text: None):
    """Install if needed, write FastFlags + mods, start the player and live-inject flags."""
    global LAST_LAUNCH_PID
    LAST_LAUNCH_PID = 0
    uri = ls.uri if ls else None
    do_launch = not (ls and ls.active("nolaunch"))
    mutex = NamedMutex("Bootstrapper")
    progress(1, "Connecting...")
    mutex.acquire()
    try:
        st = load_state()
        offline = False
        manifest = None
        err = init_connectivity()
        if err is None:
            try:
                ver, channel = resolve_target(s, ls)
            except Exception as e:
                log("version lookup failed: %s" % e)
                err = e
        if err is not None:
            ver = st.get("version", "")
            if not (ver and is_installed(ver)):
                raise err
            offline = True
            log("offline, launching installed %s" % ver)
        force = bool(ls and ls.active("force")) or bool(s.get("force_reinstall"))
        reinstalled = False
        if not offline:
            if force or not is_installed(ver):
                if force:
                    shutil.rmtree(version_dir(ver), ignore_errors=True)
                manifest = fetch_manifest(ver)
                install_version(ver, progress, manifest)
                st = load_state()
                reinstalled = True
        if reinstalled and s.get("force_reinstall"):
            s["force_reinstall"] = False
        s["installed"] = ver
        save_settings(s)
        vd = version_dir(ver)
        nf = nm = 0
        managed_flags = build_flags(s) if s.get("apply_flags", True) else {}
        # FastFlags never go through ClientAppSettings.json - they are injected straight
        # into the running client's flag table by the live offset injector below.
        try:
            stale = os.path.join(vd, "ClientSettings", "ClientAppSettings.json")
            if os.path.isfile(stale):
                os.remove(stale)
        except OSError:
            pass
        progress(99, "Applying modifications...")
        if s.get("apply_mods", True):
            try:
                apply_emoji(s)
            except Exception as e:
                log("emoji preset failed: %s" % e)
            nm, ok = apply_mods(ver, st, manifest if not offline else None, progress)
            if not ok:
                log("some modifications could not be applied")
        if s.get("default_launcher"):
            try:
                register_protocols(s)                 # the official bootstrapper may have reset it
            except Exception as e:
                log("protocol registration failed: %s" % e)
        cleanup_old(int(s.get("keep_versions", 1)), ver)
        if not do_launch:
            progress(100, "Done (not launching)")
            return ver, nf, nm
        progress(100, "Starting Roblox...")
        try:
            os.makedirs(ROBLOX_LOGS, exist_ok=True)
            before = set(os.listdir(ROBLOX_LOGS))
        except OSError:
            before = set()
        proc = subprocess.Popen([os.path.join(vd, "RobloxPlayerBeta.exe")] + ([uri] if uri else ["--app"]), cwd=vd)
        pid = proc.pid
        LAST_LAUNCH_PID = pid
        proc = None                                   # don't keep a handle open
        log("launched %s live_flags=%d mods=%d uri=%s pid=%s" % (ver, len(managed_flags), nm, bool(uri), pid))
        if managed_flags:
            nf = len(managed_flags)
            start_live_injector(pid, managed_flags, repeat=s.get("overlay_repeat_inject", True))
        threading.Thread(target=_sync_offsets_when_ready, args=(pid,), daemon=True,
                         name="ZstrapOffsets").start()
        logfile = wait_new_log(before)
        mutex.release()
        autoclose = start_integrations(s)
        if logfile and (s.get("enable_activity") or autoclose):
            data = base64.b64encode(json.dumps({"pid": pid, "log": logfile, "autoclose": autoclose}).encode()).decode()
            subprocess.Popen(_self_command("-watcher", data), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        elif not logfile:
            log("could not find the Roblox log file; activity tracking skipped")
        return ver, nf, nm
    finally:
        mutex.release()
