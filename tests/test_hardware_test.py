# Screen & Keyboard Test: keys held together, and the colour screens.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("hardware test: skipped (needs a display)")
    sys.exit(0)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from core import hardware_core as core                   # noqa: E402
from screens.hardware_test_screen import HardwareTestScreen, key_name  # noqa: E402

assert key_name(97) == "a" and key_name(273) == "Up" and key_name(99999) == "Key 99999"
sc = HardwareTestScreen(name="hardware_test")
sc.on_enter()
for code in (119, 97, 97, 115, 27):                      # w, a, a again (repeat), s, Esc
    Window.dispatch("on_key_down", code, 0, None, [])
assert sc.keys.held == ["w", "a", "s", "Escape"] and sc.keys.most == 4
assert sc.held.text == "w + a + s + Escape"
Window.dispatch("on_key_up", 97, 0)
assert sc.keys.held == ["w", "s", "Escape"] and "Most at once: 4" in sc.most.text
sc.clear()
assert sc.held.text == "Press some keys" and sc.seen.text == ""
sc.on_leave()
Window.dispatch("on_key_down", 119, 0, None, [])
assert not sc.keys.held                                  # not listening once you left


class T:
    pos = (5, 5)
    grab_current = None

    def grab(self, w):
        self.grab_current = w

    def ungrab(self, w):
        self.grab_current = None


view = sc.show_colours()
touch = T()
view.on_touch_down(touch)
view.on_touch_up(touch)
assert view.index == 1 and view.hint.text == ""
Window.dispatch("on_key_down", 276, 0, None, [])
assert view.index == 0
for _ in core.COLOURS:
    view.step()
assert view.index == 0
left = []
view.dismiss = lambda *a: left.append(True)
view.on_touch_down(T())
view._held()                                             # what the hold timer calls
assert left
Window.dispatch("on_key_down", 27, 0, None, [])
assert len(left) == 2
del view.dismiss
view.dismiss(animation=False)
print("hardware test: OK")
sys.stdout.flush()
os._exit(0)
