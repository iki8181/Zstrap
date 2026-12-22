# -*- coding: utf-8 -*-
"""CDN mirrors, manifests, package download and client installation."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    BASE_URLS,
    CLIENT_SETTINGS_HOSTS,
    DEFAULT_CHANNEL,
    DOWNLOADS_DIR,
    PACKAGE_DIRS,
    UA,
    VERSIONS_DIR,
    VERSION_STUDIO_HASH,
    VER_RE,
    load_state,
    log,
    save_state,
)

from .system import (
    _clear_ro,
    md5_file,
)


# ------------------------------------------------------------------ network / deployment
def http_get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def http_json(url, timeout=15):
    return json.loads(http_get(url, timeout).decode("utf-8"))


class InvalidChannel(Exception):
    pass


_base = {"url": ""}


def init_connectivity():
    """Probe all mirrors in parallel (staggered by priority); first healthy one wins. Returns None or an Exception."""
    if _base["url"]:
        return None
    q = queue.Queue()

    def probe(url, prio):
        time.sleep(prio)
        if _base["url"]:
            q.put((None, None))
            return
        try:
            body = http_get(url + "/versionStudio", 8).decode("utf-8", "replace").strip()
            if body != VERSION_STUDIO_HASH:
                raise ValueError("versionStudio mismatch from %s: %r" % (url, body))
            q.put((url, None))
        except Exception as e:
            log("mirror %s failed: %s" % (url, e))
            q.put((None, e))

    for url, prio in BASE_URLS:
        threading.Thread(target=probe, args=(url, prio), daemon=True).start()
    first_err = None
    for _ in BASE_URLS:
        url, err = q.get()
        if url:
            _base["url"] = url
            log("using mirror " + url)
            return None
        first_err = first_err or err
    return first_err or TimeoutError("All connection attempts timed out")


def get_location(resource):
    if not _base["url"]:
        err = init_connectivity()
        if err:
            raise err
    return _base["url"] + "/channel/common" + resource


def get_client_version(channel):
    """-> (version_guid, human_version). Raises InvalidChannel for unknown/private channels."""
    default = channel.lower() == DEFAULT_CHANNEL
    path = "/v2/client-version/WindowsPlayer" + ("" if default else "/channel/" + channel)
    last = None
    for host in CLIENT_SETTINGS_HOSTS:
        try:
            data = http_json(host + path)
            v = data.get("clientVersionUpload", "")
            if not VER_RE.match(v):
                raise ValueError("Unexpected version from Roblox: %r" % (v,))
            return v, data.get("version", "")
        except urllib.error.HTTPError as e:
            if not default and e.code in (401, 403, 404):
                raise InvalidChannel(str(e.code))
            last = e
        except Exception as e:
            last = e
            log("%s failed: %s" % (host, e))
    raise last


def fetch_deploy_history(limit=40):
    """Recent Windows client deployments from DeployHistory.txt, newest first."""
    text = http_get(get_location("/DeployHistory.txt"), 20).decode("utf-8", "replace")
    rx = re.compile(r"New Client (version-[0-9a-fA-F]+) at ([0-9/]+ [0-9:]+ [AP]M)\.\.\. Done!")
    rows = [(m.group(1), m.group(2)) for m in rx.finditer(text)]
    rows.reverse()
    return rows[:limit]


def parse_manifest(text):
    lines = [l.strip() for l in text.splitlines()]
    if not lines or lines[0] != "v0":
        raise ValueError("Unsupported package manifest")
    out = []
    i = 1
    while i + 3 < len(lines):
        name, md5, csize, size = lines[i], lines[i + 1], lines[i + 2], lines[i + 3]
        if not name or name == "RobloxPlayerLauncher.exe":
            break
        out.append((name, md5.lower(), int(csize), int(size)))
        i += 4
    return out


def fetch_manifest(ver):
    return parse_manifest(http_get(get_location("/%s-rbxPkgManifest.txt" % ver)).decode("utf-8", "replace"))


# ------------------------------------------------------------------ install / packages
def version_dir(ver):
    return os.path.join(VERSIONS_DIR, ver)


def is_installed(ver):
    d = version_dir(ver)
    return os.path.isfile(os.path.join(d, "RobloxPlayerBeta.exe")) and os.path.isfile(os.path.join(d, ".zxo_ok"))


def safe_extract(zf, dest, only=None):
    dest = os.path.abspath(dest)
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        if name.endswith("/"):
            continue
        if only is not None and name not in only:
            continue
        target = os.path.abspath(os.path.join(dest, name))
        if not (target == dest or target.startswith(dest + os.sep)):
            raise ValueError("Blocked unsafe path in package: %s" % name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        _clear_ro(target)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)


def download_package(ver, pkg, on_bytes=lambda n: None):
    """Downloads into the shared cache (named by md5 signature) and verifies it. Returns the zip path."""
    name, sig, csize, _size = pkg
    path = os.path.join(DOWNLOADS_DIR, sig)
    if os.path.isfile(path):
        try:
            if md5_file(path) == sig:
                on_bytes(csize)
                return path
        except OSError:
            pass
        os.remove(path)
    req = urllib.request.Request(get_location("/%s-%s" % (ver, name)), headers=UA)
    tmp = path + ".dl"
    h = hashlib.md5()
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as fh:
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            fh.write(chunk)
            h.update(chunk)
            on_bytes(len(chunk))
    if h.hexdigest() != sig:
        os.remove(tmp)
        raise ValueError("Checksum mismatch for %s" % name)
    os.replace(tmp, path)
    return path


def prune_downloads(manifest):
    keep = {m[1] for m in manifest}
    try:
        for fn in os.listdir(DOWNLOADS_DIR):
            if fn not in keep:
                try:
                    os.remove(os.path.join(DOWNLOADS_DIR, fn))
                except OSError:
                    pass
    except OSError:
        pass


def install_version(ver, progress=lambda pct, text: None, manifest=None):
    if not VER_RE.match(ver):
        raise ValueError("Invalid version string")
    if is_installed(ver):
        progress(100, "Already installed")
        return version_dir(ver)
    dest = version_dir(ver)
    tmp = dest + ".part"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    progress(1, "Fetching package manifest...")
    manifest = manifest or fetch_manifest(ver)
    pkgs = [m for m in manifest if m[0] in PACKAGE_DIRS]
    if not any(m[0] == "RobloxApp.zip" for m in pkgs):
        raise ValueError("RobloxApp.zip missing from manifest")
    total = sum(m[2] for m in pkgs) or 1
    done = [0]
    for name, sig, csize, size in pkgs:
        def on_bytes(n, name=name):
            done[0] += n
            progress(int(2 + 96 * min(done[0], total) / total), "Downloading %s" % name)
        zpath = download_package(ver, (name, sig, csize, size), on_bytes)
        progress(int(2 + 96 * min(done[0], total) / total), "Extracting %s" % name)
        with zipfile.ZipFile(zpath) as zf:
            safe_extract(zf, os.path.join(tmp, PACKAGE_DIRS[name]))
    if not os.path.isfile(os.path.join(tmp, "RobloxPlayerBeta.exe")):
        raise ValueError("RobloxPlayerBeta.exe missing after install")
    with open(os.path.join(tmp, "AppSettings.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\r\n<Settings>\r\n'
                 '\t<ContentFolder>content</ContentFolder>\r\n'
                 '\t<BaseUrl>http://www.roblox.com</BaseUrl>\r\n</Settings>\r\n')
    open(os.path.join(tmp, ".zxo_ok"), "w").close()
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)
    st = load_state()
    st["version"], st["mod_manifest"] = ver, []          # fresh install: nothing modded yet
    save_state(st)
    prune_downloads(manifest)
    progress(100, "Installed %s" % ver)
    return dest


def installed_versions():
    out = []
    try:
        for d in os.listdir(VERSIONS_DIR):
            if VER_RE.match(d) and is_installed(d):
                out.append((os.path.getmtime(version_dir(d)), d))
    except OSError:
        pass
    return [d for _m, d in sorted(out, reverse=True)]


def version_in_use(ver):
    """A running exe can't be opened for writing on Windows; rename it aside first."""
    exe = os.path.join(version_dir(ver), "RobloxPlayerBeta.exe")
    if not os.path.isfile(exe):
        return False
    try:
        with open(exe, "ab"):
            return False
    except OSError:
        return True


def cleanup_old(keep, current):
    for d in installed_versions()[max(1, keep):]:
        if d != current and not version_in_use(d):
            shutil.rmtree(version_dir(d), ignore_errors=True)
