# tests/test_textfit.py - long text stays inside popups and Learn's buttons.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.base import EventLoop
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from core import textfit, theme
from core import learn_core as L

theme.install()
EventLoop.ensure_window()
Window.size = (420, 800)
def idle():
    for _ in range(12):
        EventLoop.idle()

long = "a very long sentence about permissions and music controls " * 3
box = BoxLayout(orientation="vertical")
lbl, btn = Label(text=long), Button(text="x" * 200)
own = Label(text=long, text_size=(100, None))
box.add_widget(lbl); box.add_widget(btn); box.add_widget(own)
pop = Popup(title="t", content=box, size_hint=(0.8, 0.6)); pop.open(); idle()
assert lbl.texture_size[0] <= lbl.width and btn.texture_size[0] <= btn.width, (lbl.texture_size, btn.texture_size)
assert lbl.texture_size[1] > lbl.font_size * 2                 # wrapped onto several lines
assert own.text_size == [100, None]                            # its own setting is kept
pop.dismiss(animation=False)
print("popups OK")

from screens import learn_screen as ls
title = "Understanding Artificial Intelligence: From Mathematics to Large Language Models"
plan, _ = L.parse_plan(json.dumps({"title": title, "level": "beginner, " + long, "units": [{"title": title,
    "lessons": [{"title": title, "intro": "", "items": [{"type": "tf", "q": long, "answer": True}]}]}]}))
L.save_plan(plan)
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
for show in (sc._show_home, lambda: sc._show_plan(L.load_plan(plan["id"]))):
    show(); idle()
    wide = [w.text[:40] for w in sc.walk() if isinstance(w, Label) and not getattr(w, "shorten", False)
            and w.texture_size[0] > w.width + 1]
    assert not wide, wide
    if len(sys.argv) > 1:
        sc.export_to_png(sys.argv[1]); break
print("learn texts fit OK")
