<div align="center">
  <img alt="Zstrap" src="Images/zxoos_logo.png" width="120">
</div>

Zstrap is a Roblox launcher for Windows. It keeps its own copy of the client, launches it with your mods applied, and edits FastFlags directly in the running process. Nothing is written to `ClientAppSettings.json`.

![Zstrap settings window](Images/screenshot.png)

## Install

Download `Zstrap-Setup-2.5.exe` from [Releases](../../releases) and run it. It installs per user to `%LOCALAPPDATA%\Programs\Zstrap`, adds Start menu and desktop shortcuts, and registers an uninstaller. Windows 10 or 11, 64-bit.

`Zstrap.exe` is also published as a portable single file if you prefer not to install.

The release executable is compiled with Nuitka (LTO, no docstrings or asserts) and carries runtime guards: debugger, PEB and reverse-engineering tool detection (at start and re-checked while running), parent-process checks, a hidden-from-debugger thread, and SHA-256 checks on its bundled resources.

Build the installer with Inno Setup 6:

```
iscc installer\Zstrap.iss
```

## From source

Python 3.10 or newer.

```
pip install -r requirements.txt
python Zstrap.py --menu
```

`--menu` opens the settings window. You can also pass a `roblox-player:` URI or a `version-xxxxxxxxxxxxxxxx` build to launch it directly. Discord Rich Presence needs `pypresence`; everything else works without it.

## What it does

Zstrap installs Roblox into its own folder instead of using the official installation. When Roblox releases a new version, the launcher downloads it, applies the selected modifications and starts it. Custom fonts, emoji presets, old character sounds and the 2016 cursor are handled here.

FastFlags are edited from the FastFlags page and applied live. The Presets tab carries three packs: Max FPS & Low Latency, HD Graphics for high-end PCs, and Desync. Toggle one on and its flags replace the FastFlags tab list, where you can edit them. Settings are saved on apply and on close. The injector writes only bool, int and float values, and only into memory pages the client has already committed and marked writable. It checks the running build and the flag table layout before each pass, so a stale offset file is rejected instead of written to. A watchdog re-applies values the client resets, and Uninject restores the originals without closing Roblox.

The overlay sits above the game window. It has Inject and Uninject buttons, auto-inject when Roblox is detected, a repeat toggle and a spoof mode that hides it from screen capture. The position can be dragged and pinned. The minus button collapses it into a small badge; press Right Alt (or Right Ctrl + Right Shift) to bring it back.

Game history and Discord Rich Presence read the Roblox log to know which experience is running. Both are optional.

## Presets

One preset runs at a time. Turning one on copies its flags into the FastFlags tab, so you can edit or remove individual entries afterwards.

| Preset | What it is for |
|---|---|
| Max FPS & Low Latency | Cuts render, particle, terrain and audio cost, caps the physics step, and tightens network timers. |
| HD Graphics (High-End PC) | Unlocks full quality on strong GPUs: quality level 14, 4x MSAA, sharp texture bias, long grass and shadow distance, larger budgets. |
| Desync | Keeps the character client-side and pushes updates out fast: low physics send rate, custom simulation radius, full replication sends, zero send latency, high replication frequency. |

## Offsets

Live injection needs the flag table layout for the exact Roblox build. No offsets file is included in this repository.

Open the Dumper tab while Roblox is running and press Dump Offsets. Zstrap scans the client, finds the flag table and writes `Documents\Zstraps\offsets.hpp`. The injector reads that file on startup and after a new launch. If the running build has no matching offsets, it dumps the build automatically and continues injecting without a restart.

`zstrap/Resources/zxo_prefix_map.json` only maps short flag names to their prefixed names. It contains no addresses and no build data.

## Notes

- String flags are not injected live.
- Injection stops when the build string or layout check does not match. The client keeps running.
- Spoof mode hides the overlay from screen capture only. It does not hide Zstrap or Roblox.
- Memory writes can still be detected by anti-cheat. Write order, jitter and short-lived handles reduce the window but do not remove it.

## License

MIT. See [LICENSE](LICENSE).
