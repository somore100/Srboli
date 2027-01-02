# core/input_core.py - Input Visualizer: settings, what the panel shows, and starting or
# stopping its process. No Kivy, no tkinter: the panel itself is core/input_app.py.
#
# Key presses, mouse clicks and copied text live only in memory, for the few seconds they are
# on screen. Nothing is written to disk or sent anywhere.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import time

import app_data
from core.jsonio import read_json, write_json_atomic

CORNERS = {"bl": "Bottom left", "br": "Bottom right", "tl": "Top left", "tr": "Top right"}
DEFAULTS = {"keys": True, "mouse": True, "clipboard": False, "modifiers": True,
            "hide_clipboard": False, "duration": 2.0, "lines": 2, "scale": 100,
            "opacity": 0.85, "corner": "bl", "try_linux": False, "quit": False}
LIMITS = {"duration": (0.5, 10.0), "lines": (1, 8), "scale": (60, 220), "opacity": (0.3, 1.0)}
ALIVE_SECONDS = 3.0
PAUSE_KEY = "P"                                  # with Ctrl + Alt: stop or resume showing
MODIFIERS = ("Ctrl", "Alt", "AltGr", "Shift", "Super")
BUTTONS = ("Left", "Middle", "Right")
KEEP_KEYS = 4                                    # newest presses on screen
CLIP_CHARS = 60                                  # per line


def supported(platform=None):
    return (platform or sys.platform).startswith("win")


def experimental(platform=None, env=None):
    """Linux can be tried if the user asks: through X11. On a Wayland desktop only what is
    typed and clicked in X11 (XWayland) windows is seen."""
    env = os.environ if env is None else env
    return (platform or sys.platform).startswith("linux") and bool(env.get("DISPLAY"))


def usable(cfg):
    return supported() or (experimental() and bool(cfg.get("try_linux")))


def clean(d):
    d = d if isinstance(d, dict) else {}
    out = dict(DEFAULTS)
    for k, default in DEFAULTS.items():
        if isinstance(default, bool) and isinstance(d.get(k), bool):
            out[k] = d[k]
    for k, (lo, hi) in LIMITS.items():
        try:
            out[k] = max(lo, min(hi, type(DEFAULTS[k])(d.get(k, DEFAULTS[k]))))
        except (TypeError, ValueError):
            pass
    if d.get("corner") in CORNERS:
        out["corner"] = d["corner"]
    return out


def _dir():
    return app_data.subdir("input_view")


def config_path():
    return os.path.join(_dir(), "input_view.json")


def alive_path():
    return os.path.join(_dir(), "alive")


def load():
    return clean(read_json(config_path(), {}))


def save(cfg):
    write_json_atomic(config_path(), clean(cfg))


def touch_alive():
    try:
        with open(alive_path(), "w") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def is_running(now=None):
    try:
        return (now or time.time()) - os.path.getmtime(alive_path()) < ALIVE_SECONDS
    except OSError:
        return False


def launch_cmd():
    if getattr(sys, "frozen", False):
        return [sys.executable, "--input-view"]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, os.path.join(root, "main.py"), "--input-view"]


def start():
    """Start the panel unless it already runs. Returns (ok, message)."""
    cfg = load()
    if not usable(cfg):
        return False, "The Input Visualizer works on Windows for now."
    if is_running():
        return True, "Already running."
    cfg["quit"] = False
    save(cfg)
    try:
        from core.daemon_ipc import spawn_detached
        spawn_detached(launch_cmd())
        return True, "Started."
    except Exception as e:
        return False, f"Could not start it: {e}"


def stop():
    cfg = load()
    cfg["quit"] = True
    save(cfg)


def clip_lines(text, lines):
    """The start of `text` as at most `lines` short lines, ending in ... when cut."""
    out, cut = [], False
    for raw in text.strip().splitlines():
        raw = raw.expandtabs(4).rstrip()
        while True:
            if len(out) == lines:
                cut = True
                break
            out.append(raw[:CLIP_CHARS])
            raw = raw[CLIP_CHARS:]
            if not raw:
                break
        if cut:
            break
    if cut:
        out[-1] = out[-1][:CLIP_CHARS - 3] + "..."
    return out


class Tracker:
    """Turns "what is held down right now" into what the panel shows."""

    def __init__(self):
        self.held = set()
        self.buttons = set()
        self.presses = []                        # [[text, times, until]], oldest first
        self.clicked = {}                        # button -> lit until
        self.clip = None                         # the last clipboard text seen
        self.clip_shown, self.clip_until = None, 0.0
        self.paused = False

    def update(self, keys, buttons, clip, cfg, now):
        """`keys`: names held down; `buttons`: of BUTTONS; `clip`: the clipboard's text,
        "" when empty or private, None when it is not being read."""
        keys, buttons = set(keys), set(buttons)
        new = keys - self.held
        self.held = keys
        mods = [m for m in MODIFIERS if m in keys]
        if PAUSE_KEY in new and "Ctrl" in mods and "Alt" in mods:
            self.paused = not self.paused
            self.presses, self.clicked, self.clip_shown = [], {}, None
            new = set()
        if self.paused:
            self.buttons, self.clip = buttons, None
            return
        # what was copied before this started, or while paused, stays private
        changed = None not in (clip, self.clip) and clip != self.clip
        self.clip = clip
        if cfg["keys"]:
            for key in sorted(new - set(MODIFIERS)):
                self._press(" + ".join(mods + [key]), cfg, now)
            if cfg["modifiers"] and not (keys - set(MODIFIERS)):
                for key in [m for m in mods if m in new]:
                    self._press(" + ".join(mods), cfg, now)
                    break
        if cfg["mouse"]:
            for b in buttons - self.buttons:
                self.clicked[b] = now + min(1.0, cfg["duration"])
        self.buttons = buttons
        if cfg["clipboard"] and changed:
            self.clip_shown, self.clip_until = clip or None, now + max(4.0, cfg["duration"] * 2)
        self.presses = [p for p in self.presses if p[2] > now]

    def _press(self, text, cfg, now):
        until = now + cfg["duration"]
        last = self.presses[-1] if self.presses else None
        if last and last[0] == text and last[2] > now:
            last[1], last[2] = last[1] + 1, until
            return
        # "Ctrl" alone turns into "Ctrl + S" when the letter follows
        if last and set(last[0].split(" + ")) < set(text.split(" + ")) \
                and set(last[0].split(" + ")) <= set(MODIFIERS):
            self.presses.pop()
        self.presses.append([text, 1, until])
        del self.presses[:-KEEP_KEYS]

    def view(self, cfg, now):
        """{"keys": [text], "buttons": {name: lit} or None, "clip": [line], "paused": bool}"""
        if self.paused:
            return {"keys": [], "buttons": None, "clip": [], "paused": True}
        keys = [t if n == 1 else f"{t}  x{n}" for t, n, until in self.presses if until > now] \
            if cfg["keys"] else []
        buttons = None
        if cfg["mouse"]:
            lit = {b: b in self.buttons or self.clicked.get(b, 0) > now for b in BUTTONS}
            buttons = lit if any(lit.values()) else None
        clip = []
        if cfg["clipboard"] and self.clip_shown and self.clip_until > now:
            if cfg["hide_clipboard"]:
                clip = [f"Copied (hidden, {len(self.clip_shown)} characters)"]
            else:
                clip = clip_lines(self.clip_shown, cfg["lines"])
        return {"keys": keys, "buttons": buttons, "clip": clip, "paused": False}
