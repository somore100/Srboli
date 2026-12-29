# tests/test_cramming.py - xvfb-run -a python3 tests/test_cramming.py [--all]  (kivy screens.)
# Builds every screen at a phone size and a small laptop size and looks for cramming:
#   squeezed  a scrolling list left with less than a few lines of height
#   off       a button, box or label pushed outside the window
#   spills    text bigger than the widget it sits in
#   cut       text ending in "..." because its button or line is too narrow
# The screens in STRICT must be clean. The others are reported ( --all lists everything).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.config import Config
Config.set("graphics", "width", "360"); Config.set("graphics", "height", "740")
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.core.text import Label as CoreLabel
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
import importlib
from screens.registry import SCREENS

STRICT = {"file_sorter", "random_tools", "text_editor"}
SIZES = ((360, 740), (1100, 660))
MIN_LIST = 110          # dp: less than this and a list is a slit


def pump(n=12):
    for _ in range(n):
        Clock.tick(); time.sleep(0.005)


def problems(screen):
    found = []

    def name(w):
        t = getattr(w, "text", "") or ""
        return f"{type(w).__name__} {t[:30]!r}"

    def walk(w, scrolled):
        if w.opacity == 0 or (w.width <= 1 and w.height <= 1):
            return
        if isinstance(w, ScrollView):
            content = w.children[0] if w.children else None
            if w.do_scroll_y and content and content.height > w.height + 2 and w.height < dp(MIN_LIST):
                found.append(f"squeezed: a list is {w.height / dp(1):.0f}dp high")
        if not scrolled and isinstance(w, (Button, Label, TextInput)):
            x, y = w.to_window(w.x, w.y, False) if w.parent else (w.x, w.y)
            if x < -2 or y < -2 or x + w.width > Window.width + 2 or y + w.height > Window.height + 2:
                found.append(f"off: {name(w)}")
        if isinstance(w, (Button, Label)) and not isinstance(w, Spinner) and w.text:
            w.texture_update()
            tw, th = w.texture_size
            if tw > w.width + 4 or th > w.height + 4:
                found.append(f"spills: {name(w)} needs {tw}x{th}, has {w.width:.0f}x{w.height:.0f}")
        if isinstance(w, (Button, Label)) and w.text and w.shorten and not w.markup:
            need = CoreLabel(font_size=w.font_size, bold=w.bold).get_extents(w.text)[0]
            if need > w.width + 4:
                found.append(f"cut: {name(w)} needs {need:.0f}, has {w.width:.0f}")
        if isinstance(w, TextInput):
            return
        for child in w.children:
            walk(child, scrolled or isinstance(w, ScrollView))

    walk(screen, False)
    return found


def sample_rules(screen):
    """File Rules is judged with rules in it, the way it is used."""
    screen._rules = [{"name": f"Character {n} v2", "group": "ComfyUI", "enabled": True,
                      "logic": "AND",
                      "conditions": [{"field": "folder", "op": "is_inside", "value": "Name/v2"}],
                      "action": {"type": "move", "keep_path": True, "sidecars": True,
                                 "dest": "/home/someone/Pictures/gallery/sorted/Characters"}}
                     for n in range(12)]
    screen._refresh_rules_list()


report, bad = [], []
for width, height in SIZES:
    Window.size = (width, height)
    pump(20)
    for route, module, cls_name in SCREENS:
        try:
            screen = getattr(importlib.import_module(module), cls_name)(name=route)
            screen.size_hint, screen.size = (None, None), Window.size
            Window.add_widget(screen)
            screen.dispatch("on_pre_enter")
            screen.dispatch("on_enter")
            pump()
            if route == "file_sorter":
                sample_rules(screen)
                pump()
            found = problems(screen)
            screen.dispatch("on_pre_leave")
            screen.dispatch("on_leave")
        except Exception as e:
            found = [f"could not check: {type(e).__name__}: {e}"]
        finally:
            for child in list(Window.children):
                Window.remove_widget(child)
        for line in found:
            report.append(f"{width}x{height} {route}: {line}")
            if route in STRICT:
                bad.append(report[-1])

counts = {}
for line in report:
    key = line.split(":")[0]
    counts[key] = counts.get(key, 0) + 1
if "--all" in sys.argv:
    print("\n".join(report))
else:
    for key, n in sorted(counts.items(), key=lambda k: -k[1])[:15]:
        print(f"note: {key} - {n} cramped spot(s)")
if bad:
    print("\n".join(bad))
    sys.exit(1)
print("cramming OK")
sys.stdout.flush()
os._exit(0)
