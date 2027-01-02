# tests/test_input_view.py - what the Input Visualizer shows, and its screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("KIVY_NO_ARGS", "1")
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import input_core as ic                        # noqa: E402
from core.input_app import position                      # noqa: E402
from core.input_sources import x_name                    # noqa: E402

cfg = ic.clean({"clipboard": True, "duration": 2})
assert ic.clean({"duration": 99, "scale": "x", "corner": "zz"})["duration"] == 10
t = ic.Tracker()
t.update([], [], "secret from before", cfg, 0.0)
assert t.view(cfg, 0.0) == {"keys": [], "buttons": None, "clip": [], "paused": False}
t.update(["Ctrl"], [], "secret from before", cfg, 0.1)
assert t.view(cfg, 0.1)["keys"] == ["Ctrl"]
t.update(["Ctrl", "Shift", "S"], ["Left"], "secret from before", cfg, 0.2)
v = t.view(cfg, 0.2)
assert v["keys"] == ["Ctrl + Shift + S"] and v["buttons"]["Left"] and not v["clip"], v
for i, keys in enumerate((["A"], [], ["A"])):
    t.update(keys, [], "copied now", cfg, 0.3 + i / 100)
assert t.view(cfg, 0.4)["keys"][-1] == "A  x2" and t.view(cfg, 0.4)["clip"] == ["copied now"]
assert t.view(cfg, 20)["keys"] == [] and t.view(cfg, 20)["clip"] == []
hidden = dict(cfg, hide_clipboard=True)
assert t.view(hidden, 0.4)["clip"] == ["Copied (hidden, 10 characters)"]
# paused: nothing is recorded, and what was copied meanwhile never appears
t.update([], [], "copied now", cfg, 30)
t.update(["Ctrl", "Alt", "P"], [], "copied now", cfg, 31)
t.update(["X"], ["Left"], "password", cfg, 32)
assert t.view(cfg, 32) == {"keys": [], "buttons": None, "clip": [], "paused": True}
t.update([], [], None, cfg, 33)
t.update(["Ctrl", "Alt", "P"], [], "password", cfg, 34)
t.update([], [], "password", cfg, 35)
assert t.view(cfg, 35) == {"keys": [], "buttons": None, "clip": [], "paused": False}, t.view(cfg, 35)
assert ic.clip_lines("a" * 200, 2)[-1].endswith("...") and len(ic.clip_lines("one\ntwo", 5)) == 2
assert x_name("a") == "A" and x_name("Control_R") == "Ctrl" and x_name("KP_5") == "Num 5"
assert position("br", 100, 50, 1000, 800) == (876, 678) and position("tl", 100, 50, 1000, 800) == (24, 24)

from screens.input_view_screen import InputViewScreen    # noqa: E402
screen = InputViewScreen(name="input_view")
screen.toggle("clipboard")
assert ic.load()["clipboard"]
screen.sliders["opacity"][0].value = 50
screen.corner.text = "Top right"
assert ic.load()["opacity"] == 0.5 and ic.load()["corner"] == "tr"
print("input view OK")
