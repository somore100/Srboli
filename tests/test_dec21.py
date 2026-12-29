# Phone reports of Dec 21. needs a display: xvfb-run -a python3 tests/test_dec21.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.uix.screenmanager import Screen
from core import converter_core as cc, learn_core as L, overlay_android as o
from core.navigation import GuardedScreenManager

# a screen that does not exist yet is built when it is switched to
sm = GuardedScreenManager()
sm.add_widget(Screen(name="a"))
sm.loader = lambda name: sm.add_widget(Screen(name=name))
sm.current = "b"
assert sm.current == "b" and sm.has_screen("b")

# the phone: sound out of a video, nothing that needs ffmpeg
os.environ["ANDROID_ARGUMENT"] = "1"
assert cc.unavailable_reason("a.mp4", "m4a") is None and cc.unavailable_reason("a.mp4", "wav") is None
assert cc.unavailable_reason("a.mp4", "webm") and cc.unavailable_reason("a.mp3", "ogg")
from screens import file_converter_screen as fc
fc.shared_storage_root = lambda: "/storage/emulated/0"
assert fc.phone_dir("m4a").endswith("Music/Srboli converted")
assert fc.phone_dir("png").endswith("Pictures/Srboli converted")
assert fc.phone_dir("pdf").endswith("Documents/Srboli converted")
video = os.path.join(tempfile.mkdtemp(), "v.mp4"); open(video, "wb").write(b"0")
s = fc.FileConverterScreen(name="converter")
s.add_path(video)
assert s._group_usable("video")[0] == ["m4a", "wav"], s._group_usable("video")
del os.environ["ANDROID_ARGUMENT"]

assert "Let the AI choose" in L.MODE_LABELS.values()
prompt = L.build_prompt("cats", "beginner", L.AUTO)
assert all(f'"{m}"' in prompt for m in L.MODES)

assert [k for k, _p, _n, _o in o.parse_items("srboli\ncalc\nmusic")] == ["srboli", "calc", "music"]
normal = L.build_prompt("cats")
assert normal == L.build_prompt("cats", depth="normal") and "3-6 units" in normal
assert "10-15 units" in L.build_prompt("cats", depth="long")
assert "exhaustive" in L.build_prompt("cats", mode="map", depth="long")
assert "2-3 units" in L.build_prompt("cats", depth="basic")
print("dec 21 OK")
