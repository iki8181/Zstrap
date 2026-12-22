# -*- coding: utf-8 -*-
"""FastFlag naming, prefix map loading and value normalisation."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    APP_DIR,
    PREFIX_CACHE,
    _resource_path,
)


def infer_value(v):
    if isinstance(v, (bool, int, float)):
        return v
    t = str(v).strip()
    low = t.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if re.fullmatch(r"-?\d+", t):
        try:
            return int(t)
        except ValueError:
            return t
    return t


def _flag_str(v):
    if isinstance(v, bool):
        return "True" if v else "False"
    return str(v)


def build_flags(s):
    """Graphics presets first, then the user's custom flags (custom wins)."""
    f = {"FFlagHandleAltEnterFullscreenManually": False}     # forced off by default
    tq = s.get("texture_quality", "default")
    if tq != "default":
        f["DFFlagTextureQualityOverrideEnabled"] = True
        f["DFIntTextureQualityOverride"] = max(0, min(3, int(tq)))
    fps = int(s.get("fps_limit") or 0)
    if fps > 0:
        f["DFIntTaskSchedulerTargetFps"] = fps
    r = s.get("renderer", "default")
    if r == "d3d11":
        f["FFlagDebugGraphicsPreferD3D11"] = True
    elif r == "vulkan":
        f["FFlagDebugGraphicsPreferVulkan"] = True
    m = str(s.get("msaa", "default"))
    if m in ("1", "2", "4"):
        f["FIntDebugForceMSAASamples"] = int(m)
    if s.get("disable_dpi_scale"):
        f["DFFlagDisableDPIScale"] = True
    for k, v in s.get("flags", {}).items():
        k = str(k).strip()
        if k:
            f[k] = infer_value(v)
    return f


# ------------------------------------------------------------------ Zstrap crash-safe live FFlag injection
# Ported from the Zxo injector, with the risky parts (heap scanning locks, string writes and
# self-dumping) intentionally removed. Live writes only happen when the running Roblox build
# matches the offsets build, only on writable committed memory inside the Roblox module, and only
# for bool/int/float flags (1, 4 and 4 bytes respectively). Everything else stays JSON-only.
FLAG_PREFIXES = ("DFString", "SFString", "FString", "DFFlag", "SFFlag", "FFlag", "GFFlag",
                 "DFInt", "SFInt", "FInt", "DFLog", "SFLog", "FLog",
                 "DFFloat", "SFFloat", "FFloat")
FLAG_PREFIX_TYPE = {"DFString": "string", "SFString": "string", "FString": "string",
                    "DFFlag": "bool", "SFFlag": "bool", "FFlag": "bool", "GFFlag": "bool",
                    "DFInt": "int", "SFInt": "int", "FInt": "int",
                    "DFLog": "int", "SFLog": "int", "FLog": "int",
                    "DFFloat": "float", "SFFloat": "float", "FFloat": "float"}
RVA_MIN, RVA_MAX = 0x100000, 0x10000000
MIN_VALID_FLAGS = 500
MIN_MODULE_SIZE = 0x00800000     # a half-mapped client is never safe to write into
LIVE_STARTUP_DELAY = 3.0         # let the client finish its own init before the first write
LIVE_MAP_MARKER = 0x3F800000     # 1.0f sitting at FFlagList::Pointer on a matching build


def split_flag_prefix(name):
    """('DFInt', 'Foo') for 'DFIntFoo'; (None, name) when no known prefix."""
    for p in FLAG_PREFIXES:
        if name.startswith(p) and len(name) > len(p):
            return p, name[len(p):]
    return None, name


def clean_flag_name(flag_name):
    p, clean = split_flag_prefix(str(flag_name))
    return clean if p else str(flag_name)


def parse_prefix_map(text):
    """Build {clean_name: full_prefixed_name} from the bundled prefix map file."""
    pm = {}

    def add(token):
        p, clean = split_flag_prefix(str(token).strip())
        if p and clean and clean not in pm:
            pm[clean] = p + clean

    s = (text or "").lstrip()
    if s.startswith("{"):
        try:
            data = json.loads(s)
        except Exception:
            data = None
        if isinstance(data, dict):
            for k, v in data.items():
                add(k)
                if isinstance(v, str):
                    add(v)
            if pm:
                return pm
    for m in re.finditer(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]{2,})", text or ""):
        add(m.group(1))
    return pm


_PREFIX_LOCK = threading.Lock()
_PREFIX_MEM = {"data": None}


def _read_prefix_file(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    pm = {}
    for k, v in data.items():
        k, v = str(k).strip(), str(v).strip()
        if not k or not v:
            continue
        pk, ck = split_flag_prefix(k)
        pv, cv = split_flag_prefix(v)
        if pk and not pv:
            pm[ck] = k
        elif pv and not pk:
            pm[k] = v
        elif pk and pv:
            pm[ck] = v
    return pm


def load_prefix_map(allow_network=False):
    """Local clean -> prefixed flag map (18k+ entries in Resources/zxo_prefix_map.json)."""
    with _PREFIX_LOCK:
        if _PREFIX_MEM["data"] is not None:
            return _PREFIX_MEM["data"]
        cands = [PREFIX_CACHE, os.path.join(APP_DIR, "prefix_map.json"),
                 _resource_path("zxo_prefix_map.json")]
        pm = {}
        for path in cands:
            if path and os.path.isfile(path):
                got = _read_prefix_file(path)
                if got:
                    pm = got
                    if len(pm) > 100:
                        break
        _PREFIX_MEM["data"] = pm
        return pm


def resolve_full_flag(name, offsets_flags=None, prefix_map=None):
    """Turn a clean or prefixed flag name into its full prefixed name when possible."""
    name = str(name).strip()
    if not name:
        return None
    p, _clean = split_flag_prefix(name)
    if p:
        return name
    if prefix_map is None:
        prefix_map = load_prefix_map(allow_network=False)
    if name in prefix_map:
        return prefix_map[name]
    if offsets_flags:
        info = offsets_flags.get(name)
        if info:
            fn = str(info.get("full_name") or "")
            if split_flag_prefix(fn)[0]:
                return fn
    return None
