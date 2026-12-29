# tests/test_kivy_patches.py - needs a display (xvfb-run -a python3 tests/test_kivy_patches.py)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from core import kivy_patches as kp

assert kp.missing_internals() == [], kp.missing_internals()
logged = []
assert kp.check(logged.append) == [] and not logged, logged

# the patches must install without NameErrors and keep the callbacks' names
from kivy.uix.behaviors.button import ButtonBehavior
from kivy.uix.modalview import ModalView
kp.apply_android(Window, None)
assert ButtonBehavior._do_release.__name__ == "_do_release"
assert ModalView.open.__name__ == "open" and ModalView.dismiss.__name__ == "dismiss"

# a Kivy that lost an internal is reported, not ignored
kp.INTERNALS = kp.INTERNALS + (("kivy.uix.spinner", "Spinner", "_gone"),)
assert kp.missing_internals() == ["Spinner._gone"]
print("kivy_patches OK")

# holding a text box: a wobbling finger is not a drag, and the menu waits 0.6 s, not longer
from kivy.uix.textinput import TextInput


class Finger:
    def __init__(self, box, dx):
        self.grab_current = box
        self.osx = self.osy = self.sy = 0.5
        self.sx = 0.5 + dx / Window.width


box, moved = TextInput(), []
type_ = type("Box", (TextInput,), {"long_touch": TextInput.long_touch,
                                   "on_touch_move": lambda s, t: moved.append(t)})
kp.install_hold_menu(type_)
b = type_()
assert b.on_touch_move(Finger(b, 5)) is True and not moved
b.on_touch_move(Finger(b, 200))
assert len(moved) == 1
assert abs(kp.HOLD_SECONDS - 0.6) < 1e-9
print("hold menu OK")
