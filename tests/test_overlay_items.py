# tests/test_overlay_items.py - the floating button's ring list and its screen (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import overlay_android as o

D = [("srboli", "", "Open Srboli", False), ("calc", "", "Calculator", False),
     ("music", "", "Music panel", False)]
assert o.parse_items("srboli\ncalc\nmusic") == D
assert o.parse_items(o.encode_items(D)) == D
assert o.parse_items("") == [] and o.parse_items("nonsense\napp||x\napp|a") == []
a = ("app", "com.x.y", "My App", False)
assert o.parse_items(o.encode_items(D + [a])) == D + [a]
assert o.parse_items("calc\ncalc\nsrboli") == [D[1], D[0]]                 # no repeats
many = [("app", f"p{i}", f"A{i}", False) for i in range(20)]
assert len(o.parse_items(o.encode_items(many))) == o.MAX_ITEMS
assert o.parse_items("app|p|a|b")[0][2] == "a|b"                           # the label may hold a bar
own = [D[0], ("calc", "", "Calculator", True), ("app", "p", "A|B", True)]
assert o.parse_items(o.encode_items(own)) == own and "\n+calc\n" in "\n" + o.encode_items(own) + "\n"   # a "+" marks an own bubble
assert o.items() == D + [("record", "", "Screen recording", False)]         # off the phone: the defaults

from kivy.core.window import Window
from kivy.clock import Clock
from screens.floating_button_screen import FloatingButtonScreen
state = {"items": list(D)}
apps = [("com.a", "Alpha"), ("com.b", "Beta")]
o.supported = lambda: True
o.items = lambda: list(state["items"])
o.set_items = lambda new: state.update(items=list(new))
o.installed_apps = lambda: apps
o.is_shown = lambda: False
o.is_on = lambda: True
o.look = lambda: (1, False)
rec = {"on": False, "sound": False}
o.is_recording = lambda: rec["on"]
rp = {"on": False, "keep": 60, "saved": []}
o.is_replaying = lambda: rp["on"]
o.replay_seconds = lambda: rp["keep"]
o.toggle_replay = lambda: rp.update(on=not rp["on"])
o.save_replay = lambda seconds: rp["saved"].append(seconds)
o.next_replay_seconds = lambda: rp.update(keep=120)
o.record_sound = lambda: rec["sound"]
o.set_record_sound = lambda on: rec.update(sound=on)
o.toggle_recording = lambda: rec.update(on=not rec["on"])
o.last_recording = lambda: "Movies/Srboli/a.mp4"
o.hidden_in_recording = lambda: rec.get("hidden", False)
o.set_hidden_in_recording = lambda on: rec.update(hidden=on)
scr = FloatingButtonScreen()
Window.add_widget(scr)
for _ in range(4): Clock.tick()
assert not scr.add_app.disabled
scr.remove(D[1])
assert state["items"] == [D[0], D[2]]
scr.refresh()
texts = [getattr(c, "text", "") for c in scr.rows.walk(restrict=True)]
assert "+ Calculator" in texts, texts
scr.pick_app()
state["items"] = state["items"] + [("app", "com.a", "Alpha", False)]
scr.refresh()
assert any("App: Alpha" in getattr(c, "text", "") for c in scr.rows.walk(restrict=True))
scr.move(("app", "com.a", "Alpha", False))
assert state["items"][-1] == ("app", "com.a", "Alpha", True)                  # now a bubble of its own
scr.move(("app", "com.a", "Alpha", True))
assert state["items"][-1][3] is False                                         # and back into the ring
state["items"] = [("app", f"p{i}", f"A{i}", False) for i in range(o.MAX_ITEMS)]
scr.refresh()
assert scr.add_app.disabled                                                # the ring is full
print("overlay items OK")

# screen recording from the same page
assert scr.record_btn.text == "Record the screen" and "a.mp4" in scr.saved.text
assert scr.hide_btn.text.endswith("shown")        # the bubble can stay out of the video
scr.hide_btn.dispatch("on_release")
assert rec["hidden"] and scr.hide_btn.text.endswith("hidden")
scr.record_btn.dispatch("on_release")
assert rec["on"] and scr.record_btn.text == "Stop recording" and scr.saved.text == ""
scr.sound_btn.dispatch("on_release")
assert rec["sound"] and scr.sound_btn.text == "Microphone: on"

# replay: nothing to save until it runs, and its length is fixed while it does
scr.record_btn.dispatch("on_release")                                          # stop recording
assert scr.short_btn.disabled and scr.long_btn.disabled and scr.replay_btn.text == "Start replay"
scr.keep_btn.dispatch("on_release")
assert scr.keep_btn.text == "Replay keeps: 2 min"
scr.replay_btn.dispatch("on_release")
assert scr.replay_btn.text == "Stop replay" and scr.keep_btn.disabled and not scr.short_btn.disabled
scr.short_btn.dispatch("on_release")
scr.long_btn.dispatch("on_release")
assert rp["saved"] == [30, 120]
assert o.length_text(30) == "30 s" and o.parse_items("replay")[0][0] == "replay"

# size and logo buttons
look = {"v": (1, False)}
o.look = lambda: look["v"]
o.set_look = lambda size, logo: look.update(v=(size, logo))
scr.refresh()
assert scr.size_btn.text == "Size: small" and scr.logo_btn.text == "Shows: SRB"
scr._do(scr.next_size); scr._do(scr.swap_logo)
assert look["v"] == (2, True) and scr.size_btn.text == "Size: medium"
from screens.permission_pictures import show_steps
pop = show_steps()
for _ in range(3): Clock.tick()
pop.dismiss(animation=False)

# Android: a writable data folder, and no folder icons
import app_data
from core import folder_icons_core as fic
os.environ["ANDROID_ARGUMENT"], os.environ["ANDROID_PRIVATE"] = "x", "/tmp/priv"
assert app_data._user_data_root() == os.path.join("/tmp/priv", "srboli_userdata")
assert not fic.supported() and fic.supported("linux")
del os.environ["ANDROID_ARGUMENT"], os.environ["ANDROID_PRIVATE"]
print("floating look and Android folder checks OK")
