# -*- coding: utf-8 -*-
"""Activity watcher, history and Discord Rich Presence."""
import sys, os, re, json, time, shutil, zipfile, hashlib, subprocess, threading, traceback
import base64, ctypes, queue, stat, datetime, struct, math, random
import urllib.request, urllib.error
from ctypes import wintypes

from .config import (
    HISTORY_FILE,
    _read_json,
    _write_json,
    load_settings,
    log,
)

from .deploy import (
    http_json,
)

from .system import (
    kill_pid,
    pid_alive,
)


# ------------------------------------------------------------------ activity watcher / Discord RPC
def load_history():
    h = _read_json(HISTORY_FILE, [])
    return h if isinstance(h, list) else []


def add_history(entry):
    h = load_history()
    h.insert(0, entry)
    try:
        _write_json(HISTORY_FILE, h[:100])
    except OSError:
        pass


def universe_details(universe_id):
    """-> dict(name, creator, verified, icon) or None. Public Roblox web APIs."""
    try:
        g = http_json("https://games.roblox.com/v1/games?universeIds=%s" % universe_id).get("data", [])
        if not g:
            return None
        icon = ""
        try:
            t = http_json("https://thumbnails.roblox.com/v1/games/icons?universeIds=%s&returnPolicy=PlaceHolder"
                          "&size=128x128&format=Png&isCircular=false" % universe_id).get("data", [])
            icon = t[0].get("imageUrl", "") if t else ""
        except Exception:
            pass
        c = g[0].get("creator", {})
        return {"name": g[0].get("name", ""), "creator": c.get("name", ""),
                "verified": bool(c.get("hasVerifiedBadge")), "icon": icon}
    except Exception as e:
        log("universe lookup failed: %s" % e)
        return None


class ActivityWatcher:
    """Tails the Roblox log and tracks join / leave."""
    E_LEAVING = "[FLog::SingleSurfaceApp] leaveUGCGameInternal"
    E_JOINING = "[FLog::Output] ! Joining game"
    E_TELEPORT = "[FLog::UgcExperienceController] UgcExperienceController: doTeleport: joinScriptUrl"
    E_UNIVERSE = "[FLog::GameJoinLoadTime] Report game_join_loadtime:"
    E_UDMUX = "[FLog::Network] UDMUX Address = "
    E_JOINED = "[FLog::Network] Replicator created: "
    E_DISCONNECT = "[FLog::Network] Time to disconnect replication data:"
    P_JOINING = re.compile(r"! Joining game '([0-9a-f\-]{36})' place ([0-9]+) at ([0-9\.]+)")
    P_REFERRAL = re.compile(r"referral_page:([^,]+)")
    P_TP_TYPE = re.compile(r'JoinTypeId"%3a(\d+)%2c')
    P_UNIVERSE = re.compile(r"universeid:([0-9]+).*userid:([0-9]+)")
    P_UDMUX = re.compile(r"UDMUX Address = ([0-9\.]+), Port = [0-9]+ \| RCC Server Address = ([0-9\.]+), Port = [0-9]+")
    PRIVATE_JOIN_TYPES = (4, 6)       # NewGamePrivateGame, SpecificPrivateGame

    def __init__(self, logfile, pid, on_join=None, on_leave=None):
        self.logfile, self.pid = logfile, pid
        self.on_join, self.on_leave = on_join, on_leave
        self.in_game = False
        self.data = self._new()
        self._tp = False
        self._tp_reserved = False

    @staticmethod
    def _new():
        return {"place_id": 0, "job_id": "", "machine": "", "universe_id": 0, "user_id": 0,
                "server_type": "public", "teleport": False, "joined": 0, "left": 0}

    def feed(self, entry):
        i = entry.find(" ")
        if i == -1:
            return
        msg = entry[i + 1:]
        d = self.data
        if msg.startswith(self.E_LEAVING):
            if d["place_id"] and not self.in_game:
                self.data = self._new()               # cancelled / errored join
            return
        if not self.in_game and d["place_id"] == 0:
            if msg.startswith(self.E_JOINING):
                m = self.P_JOINING.search(msg)
                if not m:
                    return
                d["job_id"], d["place_id"], d["machine"] = m.group(1), int(m.group(2)), m.group(3)
                if self._tp:
                    d["teleport"], self._tp = True, False
                if self._tp_reserved:
                    d["server_type"], self._tp_reserved = "reserved", False
        elif not self.in_game:
            if msg.startswith(self.E_UNIVERSE):
                m = self.P_UNIVERSE.search(msg)
                if m:
                    d["universe_id"], d["user_id"] = int(m.group(1)), int(m.group(2))
                r = self.P_REFERRAL.search(msg)
                if r and ("requestprivategame" in r.group(1).lower() or "gamedetailpagejshybridevent" in r.group(1).lower()):
                    d["server_type"] = "private"
            elif msg.startswith(self.E_UDMUX):
                m = self.P_UDMUX.search(msg)
                if m and m.group(2) == d["machine"]:
                    d["machine"] = m.group(1)
            elif msg.startswith(self.E_JOINED):
                self.in_game = True
                d["joined"] = int(time.time())
                if self.on_join:
                    self.on_join(dict(d))
        else:
            if msg.startswith(self.E_DISCONNECT):
                d["left"] = int(time.time())
                finished = dict(d)
                self.in_game, self.data = False, self._new()
                if self.on_leave:
                    self.on_leave(finished)
            elif msg.startswith(self.E_TELEPORT):
                self._tp = True
                m = self.P_TP_TYPE.search(msg)
                if m and int(m.group(1)) in self.PRIVATE_JOIN_TYPES:
                    self._tp_reserved = True

    def run(self):
        for _ in range(60):                           # the log can appear a moment after the process
            if os.path.isfile(self.logfile):
                break
            time.sleep(0.5)
        else:
            return
        with open(self.logfile, "r", encoding="utf-8", errors="replace") as fh:
            while True:
                line = fh.readline()
                if line:
                    if line.endswith("\n"):
                        try:
                            self.feed(line.rstrip("\r\n"))
                        except Exception:
                            log(traceback.format_exc())
                        continue
                    time.sleep(0.2)                   # partial line, wait for the rest
                    continue
                if not pid_alive(self.pid):
                    return
                time.sleep(1)


class RichPresence:
    """Discord RPC through pypresence (optional dependency)."""
    def __init__(self, client_id, hide_buttons=True):
        self.hide_buttons = hide_buttons
        self.rpc = None
        try:
            from pypresence import Presence
            self.rpc = Presence(str(client_id))
            self.rpc.connect()
        except Exception as e:
            log("Discord RPC unavailable: %s" % e)
            self.rpc = None

    def set_game(self, d):
        if not self.rpc:
            return
        info = universe_details(d["universe_id"]) if d.get("universe_id") else None
        kw = {"start": d.get("joined") or int(time.time())}
        if info:
            kw["details"] = info["name"][:128]
            kw["state"] = ("by " + info["creator"] + (" \u2611" if info["verified"] else ""))[:128]
            if info["icon"]:
                kw["large_image"] = info["icon"]
                kw["large_text"] = info["name"][:128]
        else:
            kw["details"] = "Playing Roblox"
        if not self.hide_buttons:
            kw["buttons"] = [{"label": "See game page", "url": "https://www.roblox.com/games/%s" % d["place_id"]}]
            if d.get("server_type") == "public":
                kw["buttons"].insert(0, {"label": "Join server",
                                         "url": "roblox://experiences/start?placeId=%s&gameInstanceId=%s" % (d["place_id"], d["job_id"])})
        try:
            self.rpc.update(**kw)
        except Exception as e:
            log("RPC update failed: %s" % e)

    def clear(self):
        try:
            if self.rpc:
                self.rpc.clear()
        except Exception:
            pass

    def close(self):
        try:
            if self.rpc:
                self.rpc.clear()
                self.rpc.close()
        except Exception:
            pass


def run_watcher(b64):
    """Headless background process started by the launcher: tracks the game, drives RPC, closes integrations."""
    try:
        info = json.loads(base64.b64decode(b64).decode("utf-8"))
        s = load_settings()
        rpc = RichPresence(s["discord_client_id"], s.get("hide_rpc_buttons", True)) \
            if s.get("discord_rpc") and s.get("discord_client_id") else None
        details = {}

        def joined(d):
            if d["universe_id"]:
                details["cur"] = universe_details(d["universe_id"])
            if rpc:
                rpc.set_game(d)

        def left(d):
            det = details.pop("cur", None) or (universe_details(d["universe_id"]) if d["universe_id"] else None) or {}
            d["name"], d["creator"] = det.get("name", "Place %s" % d["place_id"]), det.get("creator", "")
            add_history(d)
            if rpc:
                rpc.clear()

        w = ActivityWatcher(info["log"], info["pid"], joined, left)
        w.run()
        if rpc:
            rpc.close()
        for p in info.get("autoclose", []):
            kill_pid(p)
    except Exception:
        log(traceback.format_exc())
