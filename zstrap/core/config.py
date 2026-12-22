# -*- coding: utf-8 -*-
"""Paths, defaults, settings and small JSON/log helpers."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes


APP_NAME = "Zstrap"
APP_VER = "2.12.0"
LOCALAPPDATA = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
APP_DIR = os.path.join(LOCALAPPDATA, "ZXOStrap")
VERSIONS_DIR = os.path.join(APP_DIR, "Versions")
DOWNLOADS_DIR = os.path.join(APP_DIR, "Downloads")
MODS_DIR = os.path.join(APP_DIR, "Modifications")
SETTINGS_FILE = os.path.join(APP_DIR, "settings.json")
STATE_FILE = os.path.join(APP_DIR, "PlayerState.json")
HISTORY_FILE = os.path.join(APP_DIR, "history.json")
LOG_FILE = os.path.join(APP_DIR, "strap.log")
ROBLOX_LOGS = os.path.join(LOCALAPPDATA, "Roblox", "logs")
for _d in (APP_DIR, VERSIONS_DIR, DOWNLOADS_DIR, MODS_DIR):
    try:
        os.makedirs(_d, exist_ok=True)
    except OSError:
        pass


def _resource_path(name):
    """Find a bundled file: Resources folder, script folder, PyInstaller _MEIPASS, or cwd."""
    cands = []
    if getattr(sys, "_MEIPASS", None):
        cands.append(os.path.join(sys._MEIPASS, name))
        cands.append(os.path.join(sys._MEIPASS, "Resources", name))
    here = None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        pass
    if here:
        # core/config.py -> core -> zstrap -> repo/dist root
        d = here
        for _ in range(4):
            cands.append(os.path.join(d, name))
            cands.append(os.path.join(d, "Resources", name))
            d = os.path.dirname(d)
    if sys.argv:
        try:
            cands.append(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), name))
            cands.append(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "Resources", name))
        except OSError:
            pass
    cands.append(os.path.join(os.getcwd(), name))
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


def _documents_dir():
    """Real Documents folder (handles OneDrive redirection), else ~/Documents."""
    try:
        from ctypes import wintypes as _wt
        _shell = ctypes.windll.shell32
        _ole = ctypes.windll.ole32
        _guid = (ctypes.c_ubyte * 16)(
            0xF3, 0xDD, 0x50, 0x31, 0x1C, 0xE4, 0x4D, 0x3A,
            0x8F, 0x8C, 0x57, 0x7B, 0x5D, 0x93, 0x8D, 0x3D)
        _ptr = ctypes.c_wchar_p()
        hr = _shell.SHGetKnownFolderPath(ctypes.byref(_guid), 0, None, ctypes.byref(_ptr))
        if hr == 0 and _ptr.value:
            path = _ptr.value
            _ole.CoTaskMemFree(_ptr)
            return path
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Documents")


APP_ICON = _resource_path("zxoos_logo.ico")
ICON_DIR = os.path.join(APP_DIR, "Icons")
OFFSETS_EXPORT_DIR = os.path.join(_documents_dir(), "Zstraps")
OFFSETS_FILE = os.path.join(OFFSETS_EXPORT_DIR, "offsets.hpp")  # local file only, never downloaded
OFFSETS_CACHE = os.path.join(APP_DIR, "offsets_cache.json")
for _d in (OFFSETS_EXPORT_DIR,):
    try:
        os.makedirs(_d, exist_ok=True)
    except OSError:
        pass
PREFIX_CACHE = os.path.join(APP_DIR, "prefix_map.json")
# Fallback pinned build for the Zstrap Modified client when no offsets cache exists yet.
ZSTRAP_FALLBACK_BUILD = "version-43c2aca1168645f1"

DEFAULT_CHANNEL = "production"
VER_RE = re.compile(r"^version-[0-9a-f]{16}$")
CHANNEL_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
UA = {"User-Agent": "Zstrap/2.12.0"}
VERSION_STUDIO_HASH = "version-012732894899482c"   # what every healthy mirror returns for /versionStudio

# CDN mirrors, lower number = higher priority
BASE_URLS = [
    ("https://setup.rbxcdn.com", 0),
    ("https://setup-aws.rbxcdn.com", 2),
    ("https://setup-ak.rbxcdn.com", 2),
    ("https://roblox-setup.cachefly.net", 2),
    ("https://s3.amazonaws.com/setup.roblox.com", 4),
]
CLIENT_SETTINGS_HOSTS = ("https://clientsettingscdn.roblox.com", "https://clientsettings.roblox.com")

# package name -> folder inside the version directory (same layout the official bootstrapper uses)
PACKAGE_DIRS = {
    "RobloxApp.zip": "", "Libraries.zip": "", "redist.zip": "", "WebView2.zip": "",
    "shaders.zip": "shaders", "ssl.zip": "ssl",
    "content-avatar.zip": "content/avatar", "content-configs.zip": "content/configs",
    "content-fonts.zip": "content/fonts", "content-sky.zip": "content/sky",
    "content-sounds.zip": "content/sounds", "content-textures2.zip": "content/textures",
    "content-models.zip": "content/models",
    "content-textures3.zip": "PlatformContent/pc/textures",
    "content-terrain.zip": "PlatformContent/pc/terrain",
    "content-platform-fonts.zip": "PlatformContent/pc/fonts",
    "content-platform-dictionaries.zip": "PlatformContent/pc/shared_compression_dictionaries",
    "extracontent-luapackages.zip": "ExtraContent/LuaPackages",
    "extracontent-translations.zip": "ExtraContent/translations",
    "extracontent-models.zip": "ExtraContent/models",
    "extracontent-textures.zip": "ExtraContent/textures",
    "extracontent-places.zip": "ExtraContent/places",
}
# WebView2RuntimeInstaller.zip is intentionally not installed (only needed when WebView2 is missing)

EMOJI_PRESETS = {  # key -> (file name, md5)
    "catmoji": ("Catmoji.ttf", "98138f398a8cde897074dd2b8d53eca0"),
    "windows11": ("Win1122H2SegoeUIEmoji.ttf", "d50758427673578ddf6c9edcdbf367f5"),
    "windows10": ("Win10April2018SegoeUIEmoji.ttf", "d8a7eecbebf9dfdf622db8ccda63aff5"),
    "windows8": ("Win8.1SegoeUIEmoji.ttf", "2b01c6caabbe95afc92aa63b9bf100f3"),
}
EMOJI_URL = "https://github.com/selvoxel/rbxcustom-fontemojis/releases/download/my-phone-is-78-percent/%s"
EMOJI_PATH = os.path.join(MODS_DIR, "content", "fonts", "TwemojiMozilla.ttf")
CUSTOM_FONT = os.path.join(MODS_DIR, "content", "fonts", "CustomFont.ttf")
FONT_FAMILIES = os.path.join(MODS_DIR, "content", "fonts", "families")

DEFAULTS = {
    "version_mode": "latest",        # latest | zstrap (our modified build) | custom
    "custom_version": "",
    "channel": DEFAULT_CHANNEL,
    "flags": {},                     # user FastFlags: name -> value(str)
    "texture_quality": "default",    # default | 0..3
    "fps_limit": 0,                  # 0 = leave Roblox default (kept for old settings / editor)
    "renderer": "default",           # default | d3d11 | vulkan
    "msaa": "default",               # default | 1 | 2 | 4
    "disable_dpi_scale": False,
    "emoji": "default",              # default | catmoji | windows11 | windows10 | windows8
    "apply_flags": True,             # "Allow Zstrap to manage Fast Flags"
    "live_inject": True,             # write supported flags directly into Roblox offsets
    "overlay_spoof": False,          # hide the overlay from screen shares / recordings
    "overlay_auto_inject": True,     # inject automatically as soon as Roblox is detected
    "overlay_repeat_inject": True,   # keep re-applying flags the client reverts
    "apply_mods": True,
    "close_on_launch": True,
    "default_launcher": False,
    "prev_handlers": {},             # protocol -> previous command line
    "installed": "",                 # last installed version
    "keep_versions": 1,
    "enable_activity": True,         # tail Roblox log (needed for RPC + activity)
    "query_server_location": True,
    "dont_exit_to_desktop_app": False,
    "discord_rpc": False,
    "discord_client_id": "",         # create your own app at discord.com/developers
    "hide_rpc_buttons": True,
    "show_account_on_profile": False,
    "integrations": [],              # [{"name","location","args","autoclose"}]
    # bootstrapper / client behaviour
    "auto_update": False,            # Automatically update Zstrap
    "confirm_launches": False,
    "background_updates": False,
    "force_reinstall": False,        # one-shot: force fresh Roblox reinstall on next launch
    "old_avatar_editor": False,
    "old_character_sounds": False,
    "cursor_type": "default",        # default | 2006 | 2013
    "theme": "Zstrap Red",           # Zstrap Red | Zstrap Obsidian | Zstrap Light
    "locale": "English",
    "bootstrapper_style": "Fluent",  # Fluent | Classic | Legacy
    "bootstrapper_icon": "Zstrap",   # Zstrap | Roblox | Roblox Studio | Custom | None
    "bootstrapper_title": APP_NAME,
    "bootstrapper_icon_custom": "",
    "custom_themes": [],             # [{"name","top","bottom","accent"}]
    "selected_custom_theme": "",
    "check_for_updates": True,
    "enable_analytics": True,
    "show_newsfeed": True,
    "test_mode": False,
}


def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("[%Y-%m-%d %H:%M:%S] ") + str(msg) + "\n")
    except OSError:
        pass


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def load_settings():
    s = json.loads(json.dumps(DEFAULTS))
    data = _read_json(SETTINGS_FILE, {})
    if isinstance(data, dict):
        s.update({k: v for k, v in data.items() if k in DEFAULTS})
    if not isinstance(s.get("flags"), dict):
        s["flags"] = {}
    if not isinstance(s.get("prev_handlers"), dict):
        s["prev_handlers"] = {}
    if not isinstance(s.get("integrations"), list):
        s["integrations"] = []
    if not CHANNEL_RE.match(str(s.get("channel", ""))):
        s["channel"] = DEFAULT_CHANNEL
    return s


def save_settings(s):
    _write_json(SETTINGS_FILE, s)


def load_state():
    st = _read_json(STATE_FILE, {})
    if not isinstance(st, dict):
        st = {}
    st.setdefault("version", "")
    st.setdefault("mod_manifest", [])
    st.setdefault("font_generated", [])
    return st


def save_state(st):
    _write_json(STATE_FILE, st)
