# Developing Srboli

[Back to the README](../README.md)

## Requirements

- Python 3.10+
- Linux (Pop!OS / Ubuntu), Windows or macOS (Android via Buildozer)

Optional, per feature — install only what you need:

- `Pillow` — image thumbnails, EXIF read/write, image previews
- `opencv-python` — video thumbnails, frame strips, video metadata
- `pygame` — Music Player playback
- the `ffmpeg`, `ffprobe` and `ffplay` programs — in-app video playback (not Python packages; see
  `core/video_stream.py`). Don't add `ffpyplayer`: its FFmpeg is GPL, and `ci/check_licences.py`
  fails a build that contains it
- `psutil` — System Stats (Linux/Windows; Android uses a bundled fallback)
- `GPUtil` or `nvidia-smi` — GPU stats
- `ping3` — ping without shelling out to the system `ping`
- `send2trash` — File Sorter's delete action uses the recycle bin when available

## Running from source

Only one copy runs at a time per config (a second launch exits). Set
`SROBOLI_MULTI=1` to allow several.

Global hotkeys for the Cover tool need `pynput`, which is optional:

```bash
pip install -r requirements-hotkeys.txt
```

## Tests

`./tests.sh` is the whole local check. With pytest:

```bash
pip install -r requirements-dev.txt
# or everything at once, to run and build (Android tools: requirements-android.txt)
pip install -r requirements-build.txt
pytest -m "not display"          # Kivy-free core tests (CI runs the tests on release tags; run them yourself first with `xvfb-run -a bash tests/run_all.sh`)
xvfb-run -a pytest               # everything, including the screen tests (Linux)
```

`python3 main.py --selftest out.txt` loads every tool and writes
`SELFTEST OK` or the failures; the release builds run it too.

A screen can bring its own check: a `self_check(ctx)` function in its module
(see `core/checks/`).

Three kinds of check, because they answer different questions:

- **Does the app work?** `core/checks/tools.py` - every tool doing real work
  (`./tests.sh tools`, Settings > Run tests).
- **Will it work on this device?** `core/checks/device.py` - memory, graphics, sound,
  microphone, certificates, permissions (Settings > Check this device).
- **Does it fit the window?** `core/checks/layout.py` + `tests/test_layout_sizes.py` -
  every screen at phone, tablet and desktop sizes. Findings are warnings; the test
  keeps `tests/layout_baseline.json` and fails only when a count goes up
  (refresh it with `SRBOLI_LAYOUT_UPDATE=1 xvfb-run -a python3 tests/test_layout_sizes.py`).

## Building an executable

Uses PyInstaller via the included `srboli.spec` (a one-folder build).

Linux / macOS:

```bash
pip install pyinstaller
pyinstaller srboli.spec
# Output: dist/Srboli/Srboli
```

Windows:

```bat
pip install pyinstaller
pyinstaller srboli.spec
REM Output: dist\Srboli\Srboli.exe
```

To include the optional global-hotkey support, install
`requirements-hotkeys.txt` and set `SROBOLI_HOTKEYS=1` before building.
Keyboard-hook libraries inside a packaged exe are a common antivirus false
positive on Windows, so it is left out by default.

## Building for Android

Uses [Buildozer](https://github.com/kivy/buildozer) via the included
`buildozer.spec` (package `org.somore100.srboli`, API 34, min API 24,
`arm64-v8a` + `armeabi-v7a`).

```bash
pip install buildozer
buildozer android debug
# Output: bin/srboli-<version>-*-debug.apk
```

On Android the app uses `core/psutil_lite.py` instead of `psutil`, and
desktop-only tools (such as Cover) are unavailable. The app version lives in
`core/version.py` and **must match** `version =` in `buildozer.spec`: Android
derives its versionCode from it, and a higher versionCode is what lets a new
APK install over the old one. Bump both on every build.

Pushing a `v*` tag also builds the Windows EXE, Linux AppImage, macOS app and
Android APK in GitHub Actions (`.github/workflows/release.yml`) and
publishes them on the repository's **Releases** page
(`Srboli-<tag>-Windows.zip`, `-x86_64.AppImage`, `.apk`, `-macOS.zip`), so
finished builds can be downloaded without opening the workflow run.

### Touch notes (Android)

Finger taps arrive from SDL once; the app switches off SDL's synthesized mouse
events so a tap is never doubled (Touch Test shows "Filter active"). Finger
touches carry `button=None`, so code that treats "has a button" as "is a mouse"
must check for a real button name (`"left"`, `"right"`).

## Project structure

```text
srboli/
├── main.py                  # App entry point (also dispatches --overlay, --daemon, --selftest)
├── app_data.py              # Config + data-directory manager
├── requirements-desktop.txt # Desktop dependencies
├── requirements-dev.txt     # Test dependencies
├── requirements-hotkeys.txt # Optional: pynput for Cover hotkeys
├── srboli.spec              # PyInstaller spec
├── buildozer.spec           # Android build
├── license.txt
├── core/                    # Logic and helpers (most of it Kivy-free and unit-tested)
│   ├── theme.py                 # Colour tokens + global widget styling
│   ├── navigation.py            # Screen manager, Loading screen, Esc / Ctrl+K
│   ├── permissions.py           # Android permission prompts, asked in context
│   ├── kivy_patches.py          # Android workarounds for Kivy internals (version-checked)
│   ├── single_instance.py       # One running copy per config
│   ├── safe_math.py             # Calculator arithmetic without eval()
│   ├── jsonio.py                # Atomic JSON writes, corrupt files quarantined
│   ├── logs.py / toast.py       # Capped log files, bottom toast messages
│   ├── window_state.py          # Remember window size and position
│   ├── selftest.py              # --selftest
│   ├── dashboard_core.py        # Dashboard sections / search / pins / recents
│   ├── file_safety.py           # "Safe to touch yet?" check + verified copy/move
│   ├── file_sorter_core.py      # Rule engine (shared with the daemon)
│   ├── file_sorter_watch.py     # Folder watcher for the background service
│   ├── backup_core.py           # Full / incremental / differential backup + restore
│   ├── sync_core.py             # One-way folder mirror (nothing deleted)
│   ├── twoway_core.py           # Two-way folder sync (keeps both versions on conflict)
│   ├── ai_core.py               # AI settings and requests (Ollama / API), off by default
│   ├── ai_rules.py              # Plain words -> a checked File Sorter rule
│   ├── transfer_core.py         # Fast Transfer engine + auto-tune
│   ├── reminders_core.py        # Reminder scheduling (shared with the daemon)
│   ├── daemon.py / daemon_ipc.py / autostart.py  # Background service
│   ├── chess_core.py            # Chess rules + AI
│   ├── infinite_mines_core.py   # Infinite Mines: seeded endless world, blasts, healing (no dependencies)
│   ├── math_steps_core.py       # Math Steps: parser, step checker, hints, linear + quadratic solver (no dependencies)
│   ├── learn_core.py            # Course engine for Learn
│   ├── disk_usage_core.py       # One-pass folder scan: folder sizes, biggest files, kinds for Disk Space
│   ├── folder_icons_core.py     # Coloured / picture folder icons for Folder Colors (gio, .directory, desktop.ini)
│   ├── clipboard_history_core.py # Clipboard History: newest-first list, dedupe, pins, search, optional save
│   ├── qr_core.py               # QR Code: own encoder (versions 1-10, L/M), PNG export, OpenCV image scan, Wi-Fi text
│   ├── color_core.py            # Colour Picker: parse/convert HEX-RGB-HSL, contrast, screen/picture sampling, palette
│   ├── image_tools_core.py      # Image Tools: batch shrink/compress/convert, resize/upscale (percent, longest side, exact), combine into one image
│   ├── precision_canvas_core.py # Precision Canvas: objects, safe calculator, snapping, view maths, history, .srbd files, SVG/PNG export
│   ├── studio_data.py           # Srboli Studio: table formulas / sort / filter, chart data and layout, picture headers
│   ├── studio_export.py         # Srboli Studio: slide list / order, output sizes, PNGs to PDF
│   ├── studio_core.py           # Srboli Studio: document model, frames/groups, resize/turn maths, snapping, view, undo, .srbcanvas packages
│   ├── plot_analysis.py         # Function Plotter: roots, extrema, intersections, tangents, input-bar parser
│   ├── drawing_core.py          # Drawing: strokes, undo/redo/clear history, Pillow rendering to PNG
│   ├── pdf_tools_core.py        # PDF Tools: page-range parsing, merge, split, extract (pypdf, loaded on use)
│   ├── pomodoro_core.py         # Pomodoro: phase state machine on an injected clock, settings, per-day totals
│   ├── regex_json_core.py       # JSON parse/format, tree rows and path lookup (used by Text Workbench; also the CLI)
│   ├── cleanup_core.py          # Cleanup: junk categories, safe scan/clean (symlink/age/root checks), memory-hungry process list
│   ├── refresher_core.py        # Cleanup > Srboli memory: which tools are safe to unload, cache clearing, own-memory numbers
│   ├── cli.py                   # command line mode (--cli): one COMMANDS table, text or --json output, exit codes
│   ├── mcp_server.py            # MCP server (--mcp): off by default, user-chosen commands and folders, JSON-RPC over stdio
│   ├── cursor_core.py           # Cursor Overlay: settings, shape drawing instructions, process start/stop
│   ├── input_core.py            # Input Visualizer: settings, what the panel shows, process start/stop
│   ├── input_sources.py         # keys and buttons held down, from Windows or X11
│   ├── input_app.py             # the panel process (tkinter): click-through, in a screen corner
│   ├── cursor_app.py            # the overlay process (tkinter, Windows): click-through window following the pointer
│   ├── startup_core.py          # Startup Manager: list/switch login-start entries (Linux .desktop, Windows Run + StartupApproved)
│   ├── when_done_core.py        # Power Off When Done (Countdown & Task Timer tab): quiet-detection state machine, process/network/CPU/disk sampler, power commands
│   ├── json_repair.py           # reads AI-written JSON: fixes code fences, curly quotes, trailing commas; errors name line and column
│   ├── safe_write.py            # never-clobber helpers: unique names, no-overwrite rename, atomic text and image saves (Gallery, Text Editor, Metadata)
│   ├── text_handles.py          # removes selection handles left floating after a popup closes or the screen changes
│   ├── android_orientation.py   # Android: follow the phone rotation setting (turn when auto-rotate is on, stay when locked)
│   ├── gallery_session.py       # Gallery Sorter: remembers the last session for "Continue where you left off?"
│   ├── clean_env.py             # Launch system programs without the AppImage's bundled libraries
│   ├── file_inspect_core.py     # File type by contents, dates, permissions, checksums and previews for File Inspector
│   ├── calc_core.py             # Calculator engine for the bubble calculator (safe expression evaluator, formatting)
│   ├── macro_core.py            # Click / drag macros: model, timing plan, save / load
│   ├── bulk_rename_core.py      # Rules, preview, safe two-phase rename and undo (File Rules' Rename tab)
│   ├── text_workbench_core.py   # Lines, extract, regex, diff and stats for Text Workbench
│   ├── outline_core.py / slides_core.py / table_core.py  # kept for Studio's later tables / slides phases
│   ├── converter_core.py        # File Converter engine
│   ├── cover_core.py / cover_app.py  # Cover boxes (separate tkinter process)
│   ├── desktop_entry.py         # .desktop launcher builder
│   ├── launch_target.py         # --open flag, tool-name matching, hand-off to a running copy
│   ├── touch_dedupe.py / tap_guard.py  # Ghost-tap filters
│   ├── notify.py                # Desktop notifications
│   ├── android_storage.py / psutil_lite.py  # Android helpers
│   ├── pathbar.py / seekbar.py / tickbox.py  # Shared widgets
│   └── version.py               # The one place the app version lives
├── screens/
│   ├── registry.py              # Single source of truth for the screen list
│   ├── dashboard_screen.py      # Tile dashboard
│   ├── scaffold.py              # ToolScreen: shared top bar + content width
│   ├── settings_screen.py / data_location.py
│   ├── dialogs.py               # Shared confirm / message popups
│   └── *_screen.py              # One file per tool (see TOOLS.md)
└── tests/                       # Run with pytest; each test_*.py also runs on its own
```

## Advanced logging

For diagnosing input problems (ghost taps, frozen clicks) and UI stalls.
Off by default; turn it on in **Settings > Advanced logging**. It applies
immediately, no restart needed.

It writes `Srboli_advanced.log` into the `logs` folder of your data
directory (the previous run is kept as `Srboli_advanced.prev.log`; the file is
capped at about 1.5 MB). Each line is timestamped and tagged:

| Tag | What it records |
|---|---|
| `env` | Platform, Kivy version, input providers and `[input]` config at start |
| `touch` | Every down/up: device, button, position, widgets under it, other active touches |
| `key` | Key presses (typed letters are not recorded, only Ctrl/Alt shortcuts) |
| `screen` | Every screen change |
| `build` | How long each screen took to build |
| `stall` | The main loop was blocked for more than 0.35 s |

A separate `Srboli_boot.log` of start-up breadcrumbs is always kept, to show
where the app got stuck if it freezes on launch.

## Android signing

`ci/sign_apk.sh` signs the APK after the build. Two keys, both GitHub secrets:

- `ANDROID_DEBUG_KEYSTORE_B64`: the key every release up to 6.1 used. Keep it:
  Android 7 and 8 still check it, and it vouches for the new one.
- `ANDROID_RELEASE_KEYSTORE_B64` + `ANDROID_RELEASE_KEY_PASSWORD`: the release
  key, created once with `bash ci/make_release_key.sh`. Android 9 and newer see
  this one.

A phone that has installed an APK signed with the release key will not accept a
later one signed only with the old key, so never remove those secrets. The
`android-signing-lineage` file from a build holds no private keys; keep a copy.
