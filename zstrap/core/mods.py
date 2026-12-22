# -*- coding: utf-8 -*-
"""Content modifications: custom font, emoji and restore manifests."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    CUSTOM_FONT,
    EMOJI_PATH,
    EMOJI_PRESETS,
    EMOJI_URL,
    FONT_FAMILIES,
    MODS_DIR,
    PACKAGE_DIRS,
    log,
    save_state,
)

from .system import (
    _clear_ro,
    md5_file,
)

from .deploy import (
    download_package,
    fetch_manifest,
    http_get,
    safe_extract,
    version_dir,
)


# ------------------------------------------------------------------ mods
def handle_custom_font(vd, st):
    """Instead of replacing fonts, rewrite the font family manifests to point at CustomFont.ttf."""
    gen = st.setdefault("font_generated", [])
    if os.path.isfile(CUSTOM_FONT):
        os.makedirs(FONT_FAMILIES, exist_ok=True)
        src_dir = os.path.join(vd, "content", "fonts", "families")
        if not os.path.isdir(src_dir):
            return
        for fn in os.listdir(src_dir):
            out = os.path.join(FONT_FAMILIES, fn)
            if os.path.exists(out) and fn not in gen:
                continue                                  # user's own family file, leave it
            try:
                with open(os.path.join(src_dir, fn), "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                changed = False
                for face in data.get("faces", []):
                    if face.get("assetId") != "rbxasset://fonts/CustomFont.ttf":
                        face["assetId"] = "rbxasset://fonts/CustomFont.ttf"
                        changed = True
                if changed:
                    with open(out, "w", encoding="utf-8") as fh:
                        json.dump(data, fh, indent=2)
                    if fn not in gen:
                        gen.append(fn)
            except (OSError, ValueError) as e:
                log("font family %s: %s" % (fn, e))
    else:
        for fn in list(gen):
            try:
                os.remove(os.path.join(FONT_FAMILIES, fn))
            except OSError:
                pass
            gen.remove(fn)


def apply_emoji(s):
    kind = s.get("emoji", "default")
    if kind == "default" or kind not in EMOJI_PRESETS:
        if os.path.isfile(EMOJI_PATH) and any(md5_file(EMOJI_PATH) == h for _f, h in EMOJI_PRESETS.values()):
            _clear_ro(EMOJI_PATH)
            os.remove(EMOJI_PATH)
        return
    fname, want = EMOJI_PRESETS[kind]
    if os.path.isfile(EMOJI_PATH) and md5_file(EMOJI_PATH) == want:
        return
    data = http_get(EMOJI_URL % fname, 60)
    if hashlib.md5(data).hexdigest() != want:
        raise ValueError("Emoji font checksum mismatch")
    os.makedirs(os.path.dirname(EMOJI_PATH), exist_ok=True)
    _clear_ro(EMOJI_PATH)
    with open(EMOJI_PATH, "wb") as fh:
        fh.write(data)


def apply_mods(ver, st, manifest=None, progress=lambda pct, text: None):
    """Copy Modifications/ over the client, skipping identical files, and restore anything that was removed
    from the folder since last time (re-extracted from the original package)."""
    vd = version_dir(ver)
    os.makedirs(MODS_DIR, exist_ok=True)
    ok = True
    handle_custom_font(vd, st)
    mod_files = []
    for root, _dirs, files in os.walk(MODS_DIR):
        for fn in files:
            src = os.path.join(root, fn)
            rel = os.path.relpath(src, MODS_DIR).replace("\\", "/")
            low = rel.lower()
            if low == "readme.txt" or low.endswith(".lock") or low.endswith(".mesh"):
                continue
            if low == "clientsettings/clientappsettings.json":
                continue                                  # flags are managed on the FastFlags tab
            mod_files.append(rel)
            dst = os.path.join(vd, rel)
            try:
                if os.path.isfile(dst) and md5_file(src) == md5_file(dst):
                    continue
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                _clear_ro(dst)
                shutil.copyfile(src, dst)
            except OSError as e:
                log("mod copy failed %s: %s" % (rel, e))
                ok = False
    # files that were mods last time but are gone now -> restore originals
    present = set(mod_files)
    by_pkg = {}
    for rel in st.get("mod_manifest", []):
        if rel in present:
            continue
        pkg = next(((n, d) for n, d in PACKAGE_DIRS.items() if d and rel.startswith(d + "/")), None)
        if pkg is None:
            try:
                p = os.path.join(vd, rel)
                _clear_ro(p)
                if os.path.isfile(p):
                    os.remove(p)
            except OSError:
                pass
            continue
        by_pkg.setdefault(pkg[0], []).append(rel[len(pkg[1]) + 1:])
    if by_pkg:
        try:
            manifest = manifest or fetch_manifest(ver)
            for name, inner in by_pkg.items():
                entry = next((m for m in manifest if m[0] == name), None)
                if entry is None:
                    continue
                progress(99, "Restoring %s" % name)
                zpath = download_package(ver, entry)
                with zipfile.ZipFile(zpath) as zf:
                    safe_extract(zf, os.path.join(vd, PACKAGE_DIRS[name]), only=set(inner))
        except Exception as e:
            log("mod restore failed: %s" % e)
            ok = False
    st["mod_manifest"] = mod_files
    save_state(st)
    return len(mod_files), ok
