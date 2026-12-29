# tests/test_keyboard_inset.py - xvfb-run -a python3 tests/test_keyboard_inset.py  (kivy screens.)
# The keyboard must never cover the Learn / Math Steps answer boxes.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.textinput import TextInput
from core.keyboard_inset import KeyboardLift, ime_height_px

assert ime_height_px() == 0                      # off Android: nothing to do

kb = {"h": 0}
root = BoxLayout(padding=10)
ti = TextInput(); root.add_widget(ti)
lift = KeyboardLift(root, height_fn=lambda: kb["h"])
lift.watch(ti)
assert list(root.padding) == [10, 10, 10, 10]

ti.focus = True; kb["h"] = 300; lift._tick(0)
assert list(root.padding) == [10, 10, 10, 310], root.padding       # lifted above the keyboard
kb["h"] = 280; lift._tick(0); assert root.padding[3] == 290         # follows the keyboard
ti.focus = False; lift._tick(0)
assert root.padding[3] == 290                                       # kept while the keyboard hides
kb["h"] = 0; assert lift._tick(0) is False                          # keyboard gone: stop polling
assert list(root.padding) == [10, 10, 10, 10], root.padding         # and restore the layout
assert lift._ev is None

# the real screens use it
from screens.math_steps_screen import MathStepsScreen
from screens.learn_screen import LearnScreen
m = MathStepsScreen(); assert isinstance(m._lift, KeyboardLift) and m.step_in in m._lift._inputs
l = LearnScreen(); assert isinstance(l._lift, KeyboardLift)
# a focused box whose keyboard was closed (Back) re-opens it on the next tap
from core.keyboard_inset import should_reopen, install_reopen
assert should_reopen(True, True, 0) and not should_reopen(True, True, 500)
assert not should_reopen(False, True, 0) and not should_reopen(True, False, 0)
class FakeTI:
    disabled = False
    def __init__(s): s.focus = True; s.downs = 0
    def collide_point(s, x, y): return x < 100
    def on_touch_down(s, touch): s.downs += 1; return True
class T:
    pos = (10, 10)
class FakeClock:
    def schedule_once(s, fn, t): fn(0)
ime = [0]
install_reopen(FakeTI, ime=lambda: ime[0], clock=FakeClock())
ti = FakeTI(); seen = []
ti.__class__.__setattr__ = lambda o, k, v: (seen.append((k, v)) if k == "focus" else None, object.__setattr__(o, k, v))[1]
ti.on_touch_down(T())
assert seen == [("focus", False), ("focus", True)] and ti.downs == 1, seen    # the box keeps the touch
seen.clear(); ime[0] = 600; ti.on_touch_down(T())
assert seen == [] and ti.downs == 2            # keyboard is up: a normal tap (move the cursor)
print("keyboard inset OK")
