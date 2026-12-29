# The old looks (Settings > Legacy) and Settings in groups.
# needs kivy and a display (CI skips it: tests/test_scripts.py looks for the word "kivy")
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("legacy looks: OK (needs a display)")
    sys.exit(0)

from unittest.mock import MagicMock                           # noqa: E402
from kivy.base import EventLoop                               # noqa: E402
EventLoop.ensure_window()
import app_data                                               # noqa: E402
DATA = tempfile.mkdtemp()
app_data.set_data_dir(DATA, move_old=False)
from core import theme                                        # noqa: E402
from screens import settings_screen as st                     # noqa: E402
from screens.registry import GROUPS, OLD_GROUPS, SCREENS      # noqa: E402


def pump(seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        EventLoop.idle()
        time.sleep(0.005)


# every tool has a place in the old categories, once
old = [r for _k, _t, routes in OLD_GROUPS for r in routes]
assert sorted(old) == sorted(r for r, _m, _c in SCREENS), set(old) ^ {r for r, _m, _c in SCREENS}
assert {k for k, _t, _r in OLD_GROUPS} <= {k for k, _t, _r in GROUPS}   # folding still works

assert st.load_settings()["legacy"] == "" and st.load_settings()["settings_layout"] == "groups"
d = st.load_settings(); d["legacy"] = "bogus"; st.save_settings(d)
assert st.load_settings()["legacy"] == "" and theme.saved_legacy() == ""

# each look starts up in a process of its own (the rules load once)
CHECK = """
import os, sys
sys.path.insert(0, sys.argv[1])
os.environ["KIVY_NO_ARGS"] = "1"
from unittest.mock import MagicMock
from kivy.base import EventLoop
EventLoop.ensure_window()
import app_data
app_data.set_data_dir(sys.argv[2], move_old=False)
from core import theme
theme.install()
from kivy.uix.button import Button
from kivy.metrics import dp
from screens.dashboard_screen import Dashboard, ToolButton
d = Dashboard(lambda r: None, name="d", welcome=True); d.manager = MagicMock()
tiles = [w for w in d.walk() if isinstance(w, ToolButton)]
heads = [w.text for w in d._grid.children if isinstance(w, Button) and w.text.startswith("[")]
b = Button(text="x")
print(theme.legacy or "-", int(theme.rounded), int(b.background_normal.endswith("round.png")),
      len(tiles) > 20, any(getattr(t, "desc_label", None) for t in tiles),
      any("Math and data" in h for h in heads), tiles[0].height == dp(52),
      int(theme.MAX_CONTENT_W == dp(900)))
"""
WANT = {"": "- 1 1 False True False False 0",        # a newcomer sees "Start here"
        "5.54": "5.54 1 1 True False True True 0",
        "5.6": "5.6 0 0 True False True True 1",
        "kivy": "kivy 0 0 True False True True 0"}
for key, want in WANT.items():
    d = st.load_settings(); d["legacy"] = key; st.save_settings(d)
    out = subprocess.run([sys.executable, "-B", "-c", CHECK, ROOT, DATA], text=True,
                         capture_output=True, timeout=120)
    lines = out.stdout.strip().splitlines()
    assert lines and lines[-1] == want, (key, lines[-1:], out.stderr[-1500:])
print("four looks OK")

# Settings: groups, one open at a time, or the one long page
d = st.load_settings(); d["legacy"] = ""; st.save_settings(d)
s = st.SettingsScreen(name="settings")
EventLoop.window.add_widget(s)
s.on_pre_enter()
pump()
groups = s._groups


def on_page(widget):
    while widget is not None and widget is not s:
        widget = widget.parent
    return widget is s


assert groups.mode == "groups" and not on_page(s._rec_cb) and not on_page(s._upd_cb)
assert [k for k, (b, _t, _a) in groups.headers.items() if on_page(b)] == list(groups.headers)
groups.toggle("home"); pump()
assert on_page(s._rec_cb) and not on_page(s._upd_cb)
groups.toggle("startup"); pump()
assert on_page(s._upd_cb) and on_page(s._startup_sp) and not on_page(s._rec_cb)
groups.toggle("startup"); pump()
assert not on_page(s._upd_cb)
s._finder.box.text = "Show a \"Recent\" row"                # found in a closed group
pump()
assert s._finder.hits and on_page(s._rec_cb) and groups.opened == "home"
s._finder.box.text = ""

s._set_layout("page"); pump()
assert on_page(s._rec_cb) and on_page(s._upd_cb) and on_page(s._legacy_note)
assert not any(on_page(b) for b, _t, _a in groups.headers.values())
assert st.load_settings()["settings_layout"] == "page"
s._set_layout("groups"); pump()
assert groups.opened == "legacy" and on_page(s._legacy_note) and not on_page(s._rec_cb)

assert s._legacy_hint.text == ""
s._set_legacy("5.6")
assert st.load_settings()["legacy"] == "5.6" and "restart" in s._status.text
assert "old look" in s._legacy_hint.text and "Square" in s._legacy_note.text
s._reset_all()
assert st.load_settings()["legacy"] == ""
print("legacy looks: OK")
