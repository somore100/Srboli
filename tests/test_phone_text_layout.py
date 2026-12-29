# tests/test_phone_text_layout.py - xvfb-run -a python3 tests/test_phone_text_layout.py  (kivy screens.)
# Learn text must be sp-sized (it came out tiny), and Math Steps gives the steps room while typing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from kivy.metrics import sp
from screens import learn_screen as ls
from screens.math_steps_screen import MathStepsScreen

lb = ls._wrap_label("hello", 14)
assert abs(lb.font_size - sp(14)) < 0.01, lb.font_size
assert abs(ls._wrap_label("hello").font_size - sp(15)) < 0.01       # the default is 15 sp too

sc = MathStepsScreen(name="m")
Window.add_widget(sc); sc.size = Window.size; Window.canvas.ask_update()
for _ in range(5): Clock.tick()
before = sc._sv.height
sc._enable(True)                       # the step box is only usable once a problem is started
h_prac, h_info = sc._prac.height, sc.info.height
assert h_prac > 0 and h_info > 0
sc.step_in.focus = True
for _ in range(5): Clock.tick()
assert sc._prac.height == 0 and sc.info.height == 0 and sc._prac.disabled
assert sc._sv.height > before, (before, sc._sv.height)             # the steps list got taller
sc.step_in.focus = False
for _ in range(5): Clock.tick()
assert sc._prac.height == h_prac and sc.info.height == h_info and not sc._prac.disabled
assert abs(sc._sv.height - before) < 1

# long answer options wrap and the button grows to fit (they were cut off on one line)
from kivy.uix.boxlayout import BoxLayout
from core import learn_core as LC
long_txt = "A mathematical system that processes inputs and produces outputs from what it learned"
short_b, long_b = ls._choice_btn("Short", lambda: None), ls._choice_btn(long_txt, lambda: None)
host = BoxLayout(orientation="vertical", size=(Window.width, 600)); host.add_widget(short_b); host.add_widget(long_b)
Window.add_widget(host); Window.canvas.ask_update()
for _ in range(5): Clock.tick()
assert long_b.height > short_b.height >= sp(0), (long_b.height, short_b.height)
assert long_b.text_size[0] <= Window.width, long_b.text_size
# a wall of text is split into screen-sized pieces
wall = " ".join(f"Sentence number {i} explains one small idea." for i in range(20))
pieces = LC.chunk_text(wall)
assert len(pieces) >= 3 and all(len(x) <= 300 for x in pieces), [len(x) for x in pieces]
assert LC.chunk_text("- a\n- b") == ["- a\n- b"] and LC.chunk_text("") == []
assert "bullet" in LC.build_prompt("x") and "wall of text" in LC.build_prompt("x")

# a long course description folds to one short line and opens on tap
cl = ls._collapsible_text("word " * 60)
assert cl.text.endswith("(tap for more)") and len(cl.text) < 130, cl.text
class _T: pos = (5, 5)
cl.pos, cl.size = (0, 0), (100, 20)
cl.dispatch("on_touch_down", _T()); assert cl.text.startswith("word word") and "tap for more" not in cl.text
cl.dispatch("on_touch_down", _T()); assert cl.text.endswith("(tap for more)")
assert ls._collapsible_text("short").text == "short"

# Math Steps side work: an inline panel (steps stay visible); a line can be moved into the step box
sc._compact(False)
assert sc._side.height == 0 and sc._side.disabled
steps_h = sc._sv.height
sc.side_work(True)
for _ in range(3): Clock.tick()
assert sc._side.height > 0 and not sc._side.disabled
assert sc._sv.height > 0 and sc._sv.height < steps_h, (steps_h, sc._sv.height)   # steps list still there
sc.side_notes.text = "3x = 12\nx = 4"
sc.side_notes.cursor = (0, 0)
assert sc.current_line(sc.side_notes) == "3x = 12", sc.current_line(sc.side_notes)
sc._type("x")                                                   # the symbol keys type into the notes
assert sc.side_notes.text.count("x") >= 2
sc.side_notes.text = "3x = 12\nx = 4"; sc.side_notes.cursor = (0, 0)
sc.use_side_line()
assert sc.step_in.text == "3x = 12" and sc._side.height == 0
sc.side_work(); assert sc._side.height > 0 and sc.side_notes.text == "3x = 12\nx = 4"   # notes kept
sc.side_work(); assert sc._side.height == 0
print("phone text layout OK")
