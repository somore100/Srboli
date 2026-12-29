# needs a display: xvfb-run -a python3 tests/test_pin_hover.py  (kivy)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib, os, sys
os.environ["KIVY_NO_ARGS"] = "1"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.uix.button import Button
from core import hover, pin, theme
theme.install()
from screens.registry import SCREENS

assert hover.describe("< Back") == "Go back"
assert hover.describe("Zzz") is None
assert hover.describe("Zzz", tip="own") == "own"
assert hover.describe("Notes", route="text_editor", descriptions={"text_editor": "d"}) == "d"

# every screen gets exactly one Pin, on the same line as its Back button
import kivy.clock
for route, mod, cls in SCREENS + [("dashboard", "screens.dashboard_screen", "Dashboard")]:
    if route == "learn":
        continue                       # builds its Back row when it is entered
    cls = getattr(importlib.import_module(mod), cls)
    screen = cls(name=route) if route != "dashboard" else cls(open_route=print, version="t", name=route)
    button = pin.attach(screen)
    assert button is not None, route + ": no Back button found"
    assert pin.attach(screen) is button, route
    assert button.parent is pin._find_back(screen).parent, route
    button.toggle()
    EventLoop.idle()
    assert button.text == "Pinned" and Window.always_on_top, route
    button.toggle()
    EventLoop.idle()
    assert button.text == "Pin" and not Window.always_on_top, route
    Window.always_on_top = True
    pin.attach(screen, False)          # switched off in Settings
    assert button.parent is None and not Window.always_on_top, route

tips = hover.Hover(lambda: True)
b = Button(text="Undo", size_hint=(None, None), size=(100, 40), pos=(20, 200))
Window.add_widget(b)
EventLoop.idle()
assert tips.show(50, 220) is not None and tips.label.text == "Take back the last step"
tips.moved(Window, (500, 500))
assert tips.label is None
assert tips.show(500, 500) is None
tips.enabled = lambda: False
assert tips.show(50, 220) is None
print("pin and hover OK")
