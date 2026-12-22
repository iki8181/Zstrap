<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Images/Zstrap_Wordmark_White.svg">
    <source media="(prefers-color-scheme: light)" srcset="Images/Zstrap_Wordmark_Black.svg">
    <img alt="Zstrap" src="Images/Zstrap_Wordmark_White.svg" width="460">
  </picture>
</div>

<div align="center">

![Version](https://img.shields.io/badge/version-v2.12.0-e11d2e.svg)
![Platform](https://img.shields.io/badge/platform-Windows%20x64-white.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

</div>

<div align="center">
  <b>Roblox bootstrapper and modified-client launcher with live FastFlag injection, an always-on-top overlay, and a pinned modified client build.</b><br>
  FastFlags go straight into the running client's memory through its offset table, never through ClientAppSettings.json.
</div>

<br>

<div align="center">
  <img src="Images/screenshot.png" alt="Zstrap settings window" width="820">
</div>

---

## Table of Contents

- [Features](#features)
- [Installation](#installation)
- [Run from Source](#run-from-source)
- [How to Use](#how-to-use)
- [Offsets](#offsets)
- [Limits](#limits)
- [License](#license)

---

## Features

| | Feature | Description |
|:---:|:---|:---|
| ⚡ | **Live FastFlag Injection** | Writes bool, int and float flags directly into the running Roblox process. No ClientAppSettings.json is created or modified. |
| 🛡️ | **Crash-Safe Writes** | Only committed, already-writable pages inside the Roblox module are touched. `VirtualProtectEx` is never called. Every pass is gated by a build-string match and a layout check. |
| 🔁 | **Watchdog** | Re-checks the flag table about every 5 seconds with jitter and rewrites only flags the client reverted. Turn repeat off for a single pass. |
| 🎯 | **Roblox Overlay** | Always-on-top bar over the client: Inject, Uninject, auto-inject on detection, repeat toggle, spoof mode (`WDA_EXCLUDEFROMCAPTURE`) and a draggable, pinned position. |
| 🧩 | **Modified Client Mode** | Installs and launches the pinned Zstrap build matching the loaded offsets. |
| 🚀 | **Launcher Flow** | Mirror probing, channel/version installs, protocol handling, content mods (custom font, emoji presets, old character sounds, cursor), game history, activity watcher and optional Discord Rich Presence. |
| ♻️ | **Uninject** | Stops the watchdog, restores the remembered original values and leaves the client running. No restart needed. |
| 📦 | **Single Executable** | Pre-compiled Windows build on the Releases page. No Python install required. |

---

## Installation

### Windows (Recommended)

1. Open the **[Releases](../../releases)** page of this repository.
2. Download the latest `Zstrap.exe`.
3. Run it. No installer and no Python install needed.

---

## Run from Source

**Requirements:** Python 3.10+ on Windows 10/11.

```bash
pip install -r requirements.txt
python Zstrap.py --menu
```

Replace `--menu` with a `roblox-player:` / `roblox:` URI or a `version-xxxxxxxxxxxxxxxx` build to launch directly. Install `pypresence` only if you want Discord Rich Presence.

---

## How to Use

| Step | Action | Description |
|:---:|---|---|
| 1 | **Install** | Pick Latest, Zstrap Modified or a custom version on the Installation page and press Refresh/Install. |
| 2 | **Add FastFlags** | Add flags by name, import a JSON preset, or use the built-in list. Edits apply live while Roblox is running. |
| 3 | **Launch** | Press *Launch Roblox*. The overlay sits on top of the client. |
| 4 | **Inject / Uninject** | Use the overlay buttons, or let auto-inject handle it when the client is detected. |
| 5 | **Uninject** | Restores original values without closing Roblox. |

---

## Offsets

Live injection needs an offset map for the exact Roblox build. **No offset map, offsets header or offset endpoint is shipped in this repository.**

Zstrap loads, in order: a local `offsets.hpp` (application folder, next to the resource folder, or `%LOCALAPPDATA%\ZXOStrap\offsets.hpp`) or `%LOCALAPPDATA%\ZXOStrap\offsets_cache.json`. Without one, launch and FastFlag editing still work, and live injection stays off.

`zstrap/Resources/zxo_prefix_map.json` contains flag names only (clean name → prefixed name, no addresses, no version data).

---

## Limits

- Live writes cover bool, int and float flags. String flags stay non-live.
- Injection is skipped when the running build differs from the offsets build or the layout check fails. A stale offsets file fails the check instead of corrupting the client.
- Spoof mode hides the overlay from screen capture. It does not hide Zstrap or Roblox from anything else.
- The anti-cheat layer may still flag memory writes regardless of write order, jitter and short-lived handles. No tool can promise undetectability.

---

## License

MIT. See [`LICENSE`](LICENSE).
