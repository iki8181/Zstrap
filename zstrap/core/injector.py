# -*- coding: utf-8 -*-
"""Crash-safe live FastFlag injection, watchdog and restoring original values."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .flags import (
    FLAG_PREFIX_TYPE,
    LIVE_STARTUP_DELAY,
    load_prefix_map,
    resolve_full_flag,
    split_flag_prefix,
)

from .memory import (
    LiveMemory,
    _IS_WIN,
    _k32,
    _ntdll,
    running_build_string,
)

from .offsets import (
    get_offsets,
    sync_offsets,
)

from .config import (
    log,
)

from .system import (
    pid_alive,
)


def _flag_bool(value):
    s = str(value).strip().lower()
    if s in ("true", "1", "yes", "on"):
        return True
    if s in ("false", "0", "no", "off"):
        return False
    return None


def _decode_live_value(ftype, raw):
    if ftype == "bool":
        return None if not raw else raw[0] != 0
    if not raw or len(raw) < 4:
        return None
    if ftype == "int":
        return struct.unpack("<i", raw[:4])[0]
    if ftype == "float":
        v = struct.unpack("<f", raw[:4])[0]
        return v if math.isfinite(v) else None
    return None


def _same_live_value(ftype, cur, desired):
    if cur is None:
        return False
    if ftype == "bool":
        b = _flag_bool(desired)
        return b is not None and cur == b
    if ftype == "int":
        try:
            return int(cur) == int(str(desired).strip())
        except ValueError:
            return False
    if ftype == "float":
        try:
            return abs(float(cur) - float(str(desired).strip())) < 1e-4
        except ValueError:
            return False
    return False


def _encode_live_value(ftype, desired):
    if ftype == "bool":
        b = _flag_bool(desired)
        if b is None:
            return None, "Invalid bool: %r" % (desired,)
        return (b"\x01" if b else b"\x00"), ""
    if ftype == "int":
        try:
            v = int(str(desired).strip())
        except ValueError:
            return None, "Invalid int: %r" % (desired,)
        if v < -2147483648 or v > 2147483647:
            return None, "Int out of range: %s" % v
        return struct.pack("<i", v), ""
    if ftype == "float":
        try:
            v = float(str(desired).strip())
        except ValueError:
            return None, "Invalid float: %r" % (desired,)
        if not math.isfinite(v):
            return None, "Float not finite"
        try:
            return struct.pack("<f", v), ""
        except (OverflowError, struct.error):
            return None, "Float out of range: %s" % v
    return None, "Unsupported type: %s" % ftype


def _resolve_flag_type(full_name, info):
    t = str((info or {}).get("type") or "unknown")
    if t in ("bool", "int", "float", "string"):
        return t
    p, _c = split_flag_prefix(full_name or "")
    return FLAG_PREFIX_TYPE.get(p, "unknown")


def _layout_sane(mem, store, base, prefix_map):
    """Cheap sanity gate before a write pass: a handful of known bool flags must read as 0 or 1.

    The exact build string is the primary gate; this catches a stale offsets file
    that still carries the right version label but the wrong RVAs. Reading
    FFlagList::Pointer as a float was wrong - that slot holds a pointer, not 1.0.
    """
    if not prefix_map:
        return True
    checked = 0
    for clean, full in prefix_map.items():
        if not (full.startswith("FFlag") or full.startswith("DFFlag")):
            continue
        info = store.flags.get(clean)
        if not info:
            continue
        raw = mem.read(base + int(info["rva"]), 1)
        if raw is None:
            continue
        if raw[0] not in (0, 1):
            return False
        checked += 1
        if checked >= 8:
            return True
    return checked > 0


def inject_flags_once(pid, flags, store=None, prefix_map=None, fetch_offsets=True):
    """One guarded live-write pass. Returns a status dict; never raises on memory errors."""
    out = {"status": "retry", "written": 0, "same": 0, "json_only": 0, "failed": 0,
           "missing": 0, "total": 0, "running": "unknown", "offsets": "", "message": ""}
    if not _IS_WIN or not _k32 or not _ntdll:
        out.update(status="unavailable", message="Live injection is only available on Windows.")
        return out
    if not pid:
        out.update(status="skipped", message="No Roblox process id.")
        return out
    running = running_build_string(pid)
    out["running"] = running
    if running == "unknown":
        out.update(status="retry", message="Waiting for the Roblox process to finish starting...")
        return out
    try:
        if store is None or not store.valid() or store.build != running:
            store = sync_offsets(pid) or store
    except Exception:
        pass
    if store is None or not store.valid():
        out.update(status="no_offsets",
                   message="No FastFlag offsets for this build yet - FastFlags stay JSON-only.")
        return out
    out["offsets"] = store.build or ""
    if not store.build or running != store.build:
        out.update(status="mismatch",
                   message="Offsets are for %s, client is %s - live injection skipped." %
                           (store.build or "unknown", running))
        return out
    if prefix_map is None:
        prefix_map = load_prefix_map(allow_network=False)
    mem = LiveMemory(pid)
    if not mem.ok():
        mem.close()
        out.update(status="retry", message="Waiting for RobloxPlayerBeta.exe to load...")
        return out
    base, msize = mem.base, mem.size
    if not _layout_sane(mem, store, base, prefix_map):
        mem.close()
        out.update(status="mismatch",
                   message="Offsets layout does not match the running client - live injection skipped, JSON only.")
        return out
    time.sleep(random.uniform(0.01, 0.12))               # anti-detection: no fixed pass cadence
    written = same = json_only = failed = missing = 0
    notes = []
    items = list((flags or {}).items())
    random.shuffle(items)                                # anti-detection: no fixed write order
    try:
        for _i, (raw_name, raw_val) in enumerate(items):
            if _i and _i % 16 == 0:
                time.sleep(0.004 + random.random() * 0.006)   # no burst writes, no fixed cadence
            full = resolve_full_flag(raw_name, store.flags, prefix_map)
            if not full:
                missing += 1
                continue
            _p, clean = split_flag_prefix(full)
            info = store.flags.get(clean if clean else full)
            if info is None:
                info = store.flags.get(str(raw_name).strip())
            if info is None:
                missing += 1
                continue
            ftype = _resolve_flag_type(full, info)
            if ftype not in ("bool", "int", "float"):
                json_only += 1                           # strings / logs / unknowns never written live
                continue
            addr = base + int(info["rva"])
            width = 1 if ftype == "bool" else 4
            if addr < base or addr + width > base + msize:
                failed += 1
                notes.append("%s: outside module" % full)
                continue
            cur = _decode_live_value(ftype, mem.read(addr, width))
            if cur is None:
                failed += 1
                notes.append("%s: unreadable" % full)
                continue
            if _same_live_value(ftype, cur, raw_val):
                same += 1
                continue
            data, err = _encode_live_value(ftype, raw_val)
            if data is None:
                failed += 1
                notes.append("%s: %s" % (full, err))
                continue
            prev = mem.read(addr, width)
            if prev is not None:
                _remember_original(pid, addr, prev)      # uninject puts this back
            ok, msg = mem.write(addr, data)
            if not ok:
                if msg.startswith("JSON_ONLY"):
                    json_only += 1
                else:
                    failed += 1
                    notes.append("%s: %s" % (full, msg))
                continue
            # read-back verification - a write that did not stick counts as failed
            if not _same_live_value(ftype, _decode_live_value(ftype, mem.read(addr, width)), raw_val):
                failed += 1
                notes.append("%s: read-back mismatch" % full)
                continue
            written += 1
    finally:
        mem.close()
    out.update(written=written, same=same, json_only=json_only, failed=failed, missing=missing,
               total=len(flags or {}))
    msg = "Live offsets %s: %d written, %d already set, %d JSON-only, %d failed, %d not in offsets" % (
        running, written, same, json_only, failed, missing)
    if notes:
        msg += " (" + "; ".join(notes[:3]) + (", ..." if len(notes) > 3 else "") + ")"
    out["message"] = msg
    if written or same:
        out["status"] = "ok"
    else:
        out["status"] = "skipped"
        if json_only and not failed and not missing:
            out["message"] = "Offsets %s: %d flag(s) are JSON-only (strings/read-only) - no live writes." % (
                running, json_only)
    return out


_LIVE_LOCK = threading.RLock()
_LIVE_STATE = {"stage": "idle", "message": "No live injection session yet.", "pid": 0,
               "running": "", "offsets": "", "written": 0, "updated": 0.0}
_LIVE_GEN = 0


def get_live_status():
    with _LIVE_LOCK:
        return dict(_LIVE_STATE)


def _set_live_state(stage, message, pid=0, quiet=False, **extra):
    changed = False
    with _LIVE_LOCK:
        if _LIVE_STATE.get("stage") != stage or _LIVE_STATE.get("message") != message:
            changed = True
        _LIVE_STATE.update({"stage": stage, "message": message, "pid": int(pid or 0),
                            "updated": time.time()})
        _LIVE_STATE.update(extra)
    if changed and not quiet:
        log("live: " + str(message))


def start_live_injector(pid, flags, repeat=True):
    """Start the guarded background injector for a running Roblox.

    repeat=True keeps a watchdog that re-applies flags the client reverts;
    repeat=False does a single pass and stops (anti-ban: less traffic).
    """
    if not pid or not flags or not _IS_WIN:
        return None
    global _LIVE_GEN
    with _LIVE_LOCK:
        _LIVE_GEN += 1
        gen = _LIVE_GEN
    _set_live_state("waiting", "Waiting for Roblox (PID %s) to load..." % pid, pid=pid)
    t = threading.Thread(target=_live_inject_worker, args=(gen, pid, dict(flags), bool(repeat)),
                         daemon=True, name="ZstrapLiveInject")
    t.start()
    return t


def _live_inject_worker(gen, pid, flags, repeat=True):
    def current():
        with _LIVE_LOCK:
            return _LIVE_GEN == gen

    store = None
    pm = load_prefix_map(allow_network=False)
    res = None
    time.sleep(LIVE_STARTUP_DELAY)                       # let the client finish loading its flag system
    for attempt in range(90):                            # up to ~45 seconds for startup
        if not pid_alive(pid) or not current():
            if not pid_alive(pid):
                _set_live_state("ended", "Roblox closed before live injection could start.", pid=pid, quiet=True)
            return
        if store is None:
            store = get_offsets(force_refresh=False, allow_network=False)
        res = inject_flags_once(pid, flags, store=store, prefix_map=pm, fetch_offsets=False)
        st = res.get("status")
        if st == "ok":
            break
        if st in ("mismatch", "no_offsets"):
            # offsets for this build are being dumped in the background; keep trying
            _set_live_state(st, res.get("message", st), pid=pid, running=res.get("running", ""),
                            offsets=res.get("offsets", ""))
            time.sleep(4.0)
            continue
        if st in ("unavailable", "skipped"):
            _set_live_state(st, res.get("message", st), pid=pid, running=res.get("running", ""),
                            offsets=res.get("offsets", ""))
            return
        if attempt == 0 or attempt % 12 == 0:
            _set_live_state("waiting", res.get("message") or "Waiting for Roblox...", pid=pid,
                            quiet=(attempt > 0), offsets=res.get("offsets", ""))
        time.sleep(0.5)
    if not res or res.get("status") != "ok":
        if current() and pid_alive(pid):
            _set_live_state("timeout", "Timed out waiting for Roblox to become injectable - JSON only.",
                            pid=pid)
        return
    _set_live_state("active", res.get("message", "Live injection active."), pid=pid,
                    running=res.get("running", ""), offsets=res.get("offsets", ""),
                    written=(res.get("written", 0) or 0) + (res.get("same", 0) or 0))
    if not repeat:
        return
    # Watchdog: re-check every ~5 s (plus jitter) and only rewrite flags the client reverted.
    while current() and pid_alive(pid):
        for _ in range(50):
            if not current() or not pid_alive(pid):
                break
            time.sleep(0.1)
        time.sleep(random.uniform(0.0, 0.8))
        if not current() or not pid_alive(pid):
            break
        res2 = inject_flags_once(pid, flags, store=store, prefix_map=pm, fetch_offsets=False)
        st2 = res2.get("status")
        if st2 == "ok":
            managed = (res2.get("written", 0) or 0) + (res2.get("same", 0) or 0)
            if managed or res2.get("failed"):
                _set_live_state("active", res2.get("message", ""), pid=pid,
                                running=res2.get("running", ""), offsets=res2.get("offsets", ""),
                                written=managed, quiet=not res2.get("failed"))
        elif st2 not in ("retry", "mismatch", "no_offsets"):
            _set_live_state(st2, res2.get("message", st2), pid=pid,
                            running=res2.get("running", ""), offsets=res2.get("offsets", ""))
            return
        elif st2 in ("mismatch", "no_offsets"):
            _set_live_state(st2, res2.get("message", st2), pid=pid,
                            running=res2.get("running", ""), offsets=res2.get("offsets", ""))
    if not pid_alive(pid) and current():
        _set_live_state("ended", "Roblox exited - live injection stopped.", pid=pid, quiet=True)


def stop_live_injector():
    global _LIVE_GEN
    with _LIVE_LOCK:
        _LIVE_GEN += 1


# ---------------------------------------------------------------- uninject
_ORIGINALS = {}
_ORIG_LOCK = threading.Lock()


def _remember_original(pid, addr, raw):
    with _ORIG_LOCK:
        _ORIGINALS.setdefault((int(pid), int(addr)), bytes(raw))


def originals_count(pid=None):
    with _ORIG_LOCK:
        return sum(1 for (p, _a) in _ORIGINALS if pid is None or p == int(pid))


def revert_live(pid=None):
    """Put every captured original value back, then stop the watchdog.

    Same write rules as injection - already-writable pages only, no protection
    flips. Whatever cannot be restored stays recorded so a second call retries.
    """
    stop_live_injector()
    time.sleep(0.25)                                     # let any in-flight pass finish
    with _ORIG_LOCK:
        items = sorted(((k, v) for k, v in _ORIGINALS.items() if pid is None or k[0] == int(pid)),
                       key=lambda kv: kv[0][1])
    restored = failed = 0
    mem = None
    cur_pid = None
    try:
        for (p, addr), raw in items:
            if mem is None or cur_pid != p:
                if mem is not None:
                    mem.close()
                mem = LiveMemory(p)
                cur_pid = p
                if not mem.ok():
                    failed += len(items) - restored
                    break
            ok, _msg = mem.write(addr, raw)
            if ok:
                restored += 1
                with _ORIG_LOCK:
                    _ORIGINALS.pop((p, addr), None)
            else:
                failed += 1
            if restored and restored % 16 == 0:
                time.sleep(0.005)
    finally:
        if mem is not None:
            mem.close()
    _set_live_state("reverted",
                    "Uninjected: %d flag(s) restored to their original values." % restored,
                    pid=pid or 0)
    log("uninject: %d restored, %d left" % (restored, failed))
    return {"restored": restored, "failed": failed}
