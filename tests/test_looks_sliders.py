# tests/test_looks_sliders.py - xvfb-run -a python3 tests/test_looks_sliders.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.button import Button
from kivy.uix.slider import Slider
from core import sliders, theme

assert theme.apply_shape(False, "classic") is False and theme.EDGE == 0
assert theme.apply_shape(False, "glass") and theme.BTN_IMG.endswith("glass.png") and theme.SHEEN > 0
assert theme.apply_shape(True, "modern") and theme.BTN_IMG.endswith("round.png") and theme.EDGE > 0
theme.apply_shape(True, "nonsense"); assert theme.look == "classic"
theme.install()
theme.apply_shape(True, "glass"); theme.glass_backdrop(Window)
Window.add_widget(Button(text="x", size=(120, 40), size_hint=(None, None)))

assert sliders.clock(75) == "1:15" and sliders.fine_factor(10) == 1
assert sliders.fine_factor(dp(60)) == 0.2 and sliders.fine_factor(dp(200)) == 0.04

s = Slider(min=0, max=100, step=1, value=0, size_hint=(None, None), size=(432, 50), pos=(0, 300))
Window.add_widget(s)
for _ in range(3):
    EventLoop.idle()


class T:
    button, is_mouse_scrolling = "left", False

    def __init__(self, x, y):
        self.ud, self.grab_current = {}, None
        self.move(x, y)

    def move(self, x, y):
        self.pos, self.x, self.y = (x, y), x, y

    def grab(self, w): pass
    def ungrab(self, w): pass
    def push(self, *a): pass
    def pop(self): pass


def bubbles():
    return len(s.canvas.after.get_group("bubble"))


mid = s.center_y
t = T(s.padding + 200, mid)
assert s.on_touch_down(t) and bubbles() and 40 <= s.value <= 60, s.value
at = s.value
t.grab_current = s
t.move(t.x + 40, mid); s.on_touch_move(t)
assert s.value >= at + 7, (at, s.value)                  # normal: follows the finger
at = s.value
t.move(t.x + 100, mid + dp(80)); s.on_touch_move(t)
assert at + 3 <= s.value <= at + 8, (at, s.value)        # fine: a fifth of the way
kept = s.value
s.on_touch_up(t)
assert s.value == kept and not bubbles()                 # letting go does not jump
assert sliders.bubble_text(s) == str(int(kept))
s.bubble = lambda v: "own"
assert sliders.bubble_text(s) == "own"
print("looks and sliders OK")
