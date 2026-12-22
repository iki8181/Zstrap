<picture>
  <source media="(prefers-color-scheme: dark)" srcset="Images/Zstrap_Wordmark_White.svg">
  <source media="(prefers-color-scheme: light)" srcset="Images/Zstrap_Wordmark_Black.svg">
  <img alt="Zstrap" src="Images/Zstrap_Wordmark_White.svg" width="420">
</picture>

Zstrap is a third-party Roblox bootstrapper and modified-client launcher with a black/red settings
UI, its own pinned modified Roblox build mode, and a live FastFlag injector that writes values
straight into the running client's flag table.

![Zstrap settings window](Images/screenshot.png)

## Features

- **FastFlags, live.** Flags are written directly into the running Roblox process offsets.
  `ClientAppSettings.json` is never created or modified.
- **Crash-safe writes.** Only committed, already-writable pages inside the Roblox module are
  written (`NtWriteVirtualMemory`). `VirtualProtectEx` is never called. A build-string match and
  a layout sanity check gate every pass; original values are remembered and restored on Uninject.
- **Watchdog.** Re-checks the flag table about every 5 seconds (with jitter) and rewrites only
  flags the client reverted. Toggle off for a single pass.
- **Roblox overlay.** Small always-on-top bar over Roblox: Inject, Uninject, auto-inject on
  detection, repeat-inject toggle, and spoof mode (`SetWindowDisplayAffinity` with
  `WDA_EXCLUDEFROMCAPTURE`).
- **Modified client mode.** "Zstrap Modified" installs and launches the pinned build matching
  the offset table.
- **Launcher flow.** Mirror probing, channel/version installs, protocol handling,
  content mods (custom font, emoji presets, old character sounds, cursor), game history,
  activity watcher and optional Discord Rich Presence.

## Download and run

Releases, when published, are on the repository's Releases page. From source:

```
pip install -r requirements.txt
python Zstrap.py --menu
```

Replace `--menu` with a `roblox-player:` / `roblox:` URI or a `version-xxxxxxxxxxxxxxxx` build
to launch directly. Install [pypresence](https://github.com/qwertyquerty/pypresence) only if you
want Discord Rich Presence.

## Offsets

Live injection needs an offset map for the exact Roblox build. **No offset map, offsets header,
or offset endpoint is shipped in this repository.**

Zstrap loads, in order, a local `offsets.hpp` (application folder, next to the resource folder,
or `%LOCALAPPDATA%\ZXOStrap\offsets.hpp`) or `%LOCALAPPDATA%\ZXOStrap\offsets_cache.json`.
Without one, launch and FastFlag editing still work, and live injection stays off.

`zstrap/Resources/zxo_prefix_map.json` contains flag names only (clean name → prefixed name,
no addresses, no version data).

## Project layout

```
Zstrap/
├─ .github/
│  ├─ ISSUE_TEMPLATE/          bug report + feature request forms
│  └─ workflows/ci-release.yml compile + import smoke test
├─ Images/                     wordmark (white/black) and screenshot
├─ Scripts/build_exe.py        PyInstaller build helper
├─ zstrap/
│  ├─ app.py                   entry point (watcher mode dispatched before Qt)
│  ├─ core/
│  │  ├─ config.py             paths, defaults, settings, logging
│  │  ├─ system.py             launch args, mutex, process helpers
│  │  ├─ flags.py              flag naming, prefix map, value normalisation
│  │  ├─ offsets.py            local offsets.hpp / cache parser
│  │  ├─ memory.py             process memory access, module lookup, PID detection
│  │  ├─ injector.py           live injection, watchdog, restore
│  │  ├─ deploy.py             mirrors, manifests, install
│  │  ├─ mods.py               content mods and restore
│  │  ├─ launch.py             protocols, target resolution, prepare_and_launch
│  │  └─ integrations.py       activity watcher, history, Discord RPC
│  ├─ ui/
│  │  ├─ theme.py              colours, QSS, window chrome, animated widgets
│  │  ├─ overlay.py            Roblox overlay
│  │  ├─ widgets.py            shared widgets
│  │  ├─ dialogs.py            launch dialog
│  │  └─ main_window.py        settings window
│  └─ Resources/               icon, gear image, prefix map
├─ Zstrap.py                   launcher (`python Zstrap.py`)
├─ requirements.txt
└─ pyproject.toml
```

## Build a single executable

```
pip install pyinstaller
python Scripts/build_exe.py
```

Output lands in `dist/Zstrap.exe` with the icon and resources bundled.

## Behaviour and limits

- Live writes target bool, int and float flags (1, 4 and 4 bytes). String flags stay non-live.
- Injection is skipped if the running build string differs from the offsets build or the
  layout check fails. A stale offsets file should fail the check, not corrupt the client.
- `Uninject` stops the watchdog, waits briefly, restores the remembered original values, and
  works without restarting Roblox.
- The overlay's spoof mode hides the overlay from screen capture; it does not hide Zstrap or
  Roblox from anything else.
- The flush/anti-cheat layer may still flag memory writes regardless of write order, jitter and
  short-lived handles. There is no guarantee of undetectability.

## License

MIT. See [LICENSE](LICENSE).
