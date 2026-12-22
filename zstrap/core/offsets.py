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
_RX_FLAGOFFSETS_NS = re.compile(rb"namespace\s+FFlagOffsets\s*\{([\s\S]{0,65536}?)\}", re.M)
_STRUCT_ALIASES = {"FFlagList": "Pointer", "ValueGetSet": "ToFlag", "FlagToValue": "ToValue"}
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
            if 8 <= off <= RVA_MAX:
                structs.setdefault(nm, off)
        stripped = _RX_FLAGLIST_NS.sub(b"", stripped)
    m = _RX_FLAGOFFSETS_NS.search(stripped)
    if m:
        for nm_b, hx_b in _RX_UINTPTR.findall(m.group(1)):
            try:
                nm, off = nm_b.decode("ascii"), int(hx_b, 16)
            except (UnicodeDecodeError, ValueError):
                continue
            canonical = _STRUCT_ALIASES.get(nm)
            if canonical and 8 <= off <= RVA_MAX:
                structs.setdefault(canonical, off)
        stripped = _RX_FLAGOFFSETS_NS.sub(b"", stripped)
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

    def save(self, path=None):
        path = path or OFFSETS_CACHE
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


def get_zstrap_build(force_refresh=False):
    """The Roblox build that Zstrap's own modified client pins to (matches offsets)."""
    try:
        st = get_offsets(force_refresh=force_refresh, allow_network=False)
    except Exception:
        st = None
    if st is not None and st.build and VER_RE.match(str(st.build)):
        return st.build
    return ZSTRAP_FALLBACK_BUILD
