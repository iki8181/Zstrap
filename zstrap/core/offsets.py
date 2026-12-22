# -*- coding: utf-8 -*-
"""Local offsets.hpp / cache parser. No network access."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    APP_DIR,
    OFFSETS_CACHE,
    OFFSETS_FILE,
    VER_RE,
    ZSTRAP_FALLBACK_BUILD,
    _resource_path,
    log,
)

from .flags import (
    FLAG_PREFIX_TYPE,
    MIN_VALID_FLAGS,
    RVA_MAX,
    RVA_MIN,
    clean_flag_name,
    split_flag_prefix,
)


# offsets.hpp parser (local build file; no remote offset endpoint is contacted)
_RX_UINTPTR = re.compile(rb"(?:inline\s+constexpr\s+)?uintptr_t\s+([A-Za-z_][A-Za-z0-9_]{0,127})\s*=\s*0x([0-9a-fA-F]{1,8})")
_RX_FLAGLIST_NS = re.compile(rb"namespace\s+FFlagList\s*\{([\s\S]{0,65536}?)\}", re.M)
_RX_STRUCT_ALIASES = {"FFlagList": "Pointer", "ValueGetSet": "ToFlag", "FlagToValue": "ToValue"}
_RX_SIBLING_STRUCT = re.compile(
    rb"uintptr_t\s+(FFlagList|ValueGetSet|FlagToValue)\s*=\s*0x([0-9a-fA-F]{1,8})")
_RX_HEADER_VERSION = re.compile(rb"Roblox Version\s*:\s*(version-[0-9a-fA-F]+)")


def parse_offsets_hpp(body):
    """offsets.hpp bytes -> (flags {clean: {rva, full_name, type}}, structs, build)."""
    structs = {}
    stripped = body
    m = _RX_FLAGLIST_NS.search(stripped)
    if m:
        for nm_b, hx_b in _RX_UINTPTR.findall(m.group(1)):
            try:
                nm, off = nm_b.decode("ascii"), int(hx_b, 16)
            except (UnicodeDecodeError, ValueError):
                continue
            nm = _RX_STRUCT_ALIASES.get(nm, nm)
            if 1 <= off <= RVA_MAX:
                structs.setdefault(nm, off)
        stripped = _RX_FLAGLIST_NS.sub(b"", stripped)
    # Format B: flat FFlagList / ValueGetSet / FlagToValue siblings. Strip only
    # those three declarations so a nested FFlags block is never swallowed.
    def _sibling(mo):
        canonical = _RX_STRUCT_ALIASES[mo.group(1).decode("ascii")]
        off = int(mo.group(2), 16)
        if 1 <= off <= RVA_MAX:
            structs.setdefault(canonical, off)
        return b""
    stripped = _RX_SIBLING_STRUCT.sub(_sibling, stripped)
    flags = {}
    for nm_b, hx_b in _RX_UINTPTR.findall(stripped):
        try:
            ident, rva = nm_b.decode("ascii"), int(hx_b, 16)
        except (UnicodeDecodeError, ValueError):
            continue
        if rva < RVA_MIN or rva > RVA_MAX:
            continue
        clean = clean_flag_name(ident)
        if clean in flags:
            continue
        p, _c = split_flag_prefix(ident)
        flags[clean] = {"rva": rva, "full_name": ident,
                        "type": FLAG_PREFIX_TYPE.get(p, "unknown") if p else "unknown"}
    mb = _RX_HEADER_VERSION.search(body)
    return flags, structs, (mb.group(1).decode("ascii", "ignore") if mb else None)


class OffsetsStore:
    def __init__(self):
        self.flags = {}
        self.structs = {}
        self.build = None
        self.source = None

    def valid(self):
        return len(self.flags) >= MIN_VALID_FLAGS and bool(self.structs.get("Pointer"))

    def to_hpp(self):
        """Render this store as a C++ offsets.hpp header (FFlagOffsets namespace)."""
        order = {"Pointer": 0, "ToFlag": 1, "ToValue": 2}
        rows = []
        used = set()
        for clean, info in self.flags.items():
            ident = info.get("full_name") or clean
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ident) or ident in used:
                ident = clean
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", ident) or ident in used:
                continue
            used.add(ident)
            rows.append((ident, int(info["rva"]), info.get("type", "unknown")))
        rows.sort(key=lambda r: (r[0], r[1]))
        lines = [
            "#pragma once",
            "#include <cstdint>",
            "",
            "// Roblox Version: %s" % (self.build or "unknown"),
            "// Source: %s" % (self.source or "unknown"),
            "// Flags: %d" % len(rows),
            "",
            "namespace FFlagOffsets {",
            "    namespace FFlagList {",
        ]
        structs = sorted(self.structs.items(), key=lambda kv: (order.get(kv[0], 9), kv[0]))
        for k, v in structs:
            lines.append("        inline constexpr uintptr_t %s = 0x%x;" % (k, int(v)))
        lines += ["    }", ""]
        for ident, rva, ftype in rows:
            lines.append("    inline constexpr uintptr_t %s = 0x%x;  // %s" % (ident, rva, ftype))
        lines += ["}", ""]
        return "\n".join(lines)

    def save(self, path=None, hpp_path=None):
        path = path or OFFSETS_CACHE
        hpp_path = hpp_path or OFFSETS_FILE
        try:
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"schema_version": 1, "build": self.build, "source": self.source,
                           "structs": {k: "0x%x" % v for k, v in self.structs.items()},
                           "flags": {k: {"rva": "0x%x" % v["rva"], "full_name": v["full_name"],
                                         "type": v.get("type", "unknown")}
                                     for k, v in self.flags.items()}}, fh)
            os.replace(tmp, path)
        except OSError:
            pass
        if hpp_path and self.flags:
            try:
                os.makedirs(os.path.dirname(hpp_path), exist_ok=True)
                tmp = hpp_path + ".tmp"
                with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(self.to_hpp())
                os.replace(tmp, hpp_path)
            except OSError:
                pass

    def load_cache(self, path=None):
        path = path or OFFSETS_CACHE
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception:
            return False
        flags = {}
        for clean, info in (data.get("flags") or {}).items():
            try:
                rva = int(str(info.get("rva", "")), 16)
            except (ValueError, AttributeError, TypeError):
                continue
            if rva < RVA_MIN or rva > RVA_MAX:
                continue
            flags[clean] = {"rva": rva, "full_name": info.get("full_name") or clean,
                            "type": info.get("type") or "unknown"}
        if len(flags) < MIN_VALID_FLAGS:
            return False
        try:
            structs = {k: int(str(v), 16) for k, v in (data.get("structs") or {}).items()}
        except (ValueError, AttributeError, TypeError):
            structs = {}
        if not structs.get("Pointer"):
            return False
        self.flags, self.structs = flags, structs
        self.build = data.get("build")
        self.source = data.get("source") or "cache"
        return True


_OFFSETS_LOCK = threading.Lock()
_OFFSETS_MEM = {"store": None}


def _load_local_offsets():
    """Read offsets from a local file: offsets.hpp next to the app, or the JSON cache."""
    cands = [OFFSETS_FILE, os.path.join(APP_DIR, "offsets.hpp"), _resource_path("offsets.hpp")]
    for path in cands:
        if path and os.path.isfile(path):
            try:
                with open(path, "rb") as fh:
                    body = fh.read()
                flags, structs, build = parse_offsets_hpp(body)
                st = OffsetsStore()
                st.flags, st.structs, st.build, st.source = flags, structs, build, "local"
                if st.valid():
                    st.save()
                    return st
            except OSError:
                pass
    for path in (OFFSETS_CACHE,):
        if path and os.path.isfile(path):
            st = OffsetsStore()
            if st.load_cache(path):
                return st
    return None


def get_offsets(force_refresh=False, allow_network=False):
    """Return a valid OffsetsStore from memory or local files. Never touches the network."""
    with _OFFSETS_LOCK:
        cached = _OFFSETS_MEM["store"]
        if cached is not None and cached.valid() and not force_refresh:
            return cached
        local = _load_local_offsets()
        if local is not None:
            _OFFSETS_MEM["store"] = local
            return local
        return cached if (cached is not None and cached.valid()) else None


_SYNC_LOCK = threading.Lock()
_SYNC_TRIED = {"build": "", "at": 0.0}


def publish_offsets(st):
    """Make a freshly dumped store the one every caller sees."""
    if st is None or not st.valid():
        return
    with _OFFSETS_LOCK:
        _OFFSETS_MEM["store"] = st
    _SYNC_TRIED["build"], _SYNC_TRIED["at"] = st.build or "", time.time()


def sync_offsets(pid=None, progress=None, min_interval=45.0):
    """Offsets that match the running client. Dumps them from memory when they don't.

    Called by the launcher and the live injector, so a Roblox update is handled
    without a bundled offsets file and without a remote endpoint.
    """
    st = get_offsets(allow_network=False)
    if not pid:
        return st
    try:
        from .memory import running_build_string
        build = running_build_string(pid)
    except Exception:
        return st
    if not build or build == "unknown":
        return st
    if st is not None and st.valid() and st.build == build:
        return st
    now = time.time()
    with _SYNC_LOCK:
        if _SYNC_TRIED["build"] == build and now - _SYNC_TRIED["at"] < min_interval:
            return st
        _SYNC_TRIED["build"], _SYNC_TRIED["at"] = build, now
    fresh = None
    try:
        from .dumper import dump_offsets
        from .flags import load_prefix_map
        fresh = dump_offsets(pid, old_store=st, progress=progress,
                             prefix_map=load_prefix_map(allow_network=False))
    except Exception as e:
        log("offsets sync failed: %s" % e)
    if fresh is not None and fresh.valid() and fresh.build == build:
        publish_offsets(fresh)
        return fresh
    return st


def get_zstrap_build(force_refresh=False):
    """The Roblox build that Zstrap's own modified client pins to (matches offsets)."""
    try:
        st = get_offsets(force_refresh=force_refresh, allow_network=False)
    except Exception:
        st = None
    if st is not None and st.build and VER_RE.match(str(st.build)):
        return st.build
    return ZSTRAP_FALLBACK_BUILD
