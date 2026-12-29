# Phone reports of Dec 20, second round. needs a display: xvfb-run -a python3 tests/test_dec20b.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math, os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.clock import Clock
from screens import randomizer as rz

assert rz.sequence(1, 5, 1, "x+1") == ["2", "3", "4", "5", "6"]
assert rz.sequence(5, 1, 2, "x^2") == ["25", "9", "1"]
for bad in ((1, 10**9, 1, "x"), (1, 5, 0, "x"), (1, 5, 1, "__import__('os')")):
    try:
        rz.sequence(*bad)
        raise AssertionError(bad)
    except (ValueError, SyntaxError):
        pass

r = rz.UtilityToolsScreen(name="random_tools")
r.num_kind.text = "Counted list"
r.num_min.text, r.num_max.text, r.num_formula.text = "1", "4", "x*10"
r._gen_numbers()
assert r.num_result.text == "10\n20\n30\n40", r.num_result.text
r.num_kind.text = "Random numbers"; r.num_count.text = "3"; r._gen_numbers()
assert len(r.num_result.text.split(", ")) == 3

# Simple mode listens to the boxes; several passwords at once
r._pw_mode.text = "Simple (word+num+sym)"
r.pw_numbers.active = False; r.pw_letters.active = False; r._pw_cap.active = True
r.pw_count.text = "3"; r._gen_password()
made = r.pw_result.text.split("\n")
assert len(made) == 3 and all(p[0].isupper() and p.isalpha() for p in made), made

r.reveal_after.text = "5"; r._roll_dice()
assert r.dice_result.text == "... 5"
r.reveal_after.text = "0"; r._roll_dice()
assert r.dice_result.text[0].isdigit()

table = r.history_text(True)
assert table.startswith("time,kind,result\n") and "Dice" in table and "List" in r.history_text()

from screens.spin_screen import WheelPanel
w = WheelPanel(); w.size = (400, 700)
w._num_min.text, w._num_max.text = "1", "10"; w._fill_numbers()
labels = [l for _n, l in w.wheel._label_cache]
w.wheel.rotation_angle = 77; w.wheel.redraw()
assert [l for _n, l in w.wheel._label_cache] == labels and len(labels) == 10    # reused, not rebuilt

# a long pull must keep the points of a curve in order along the pull
pull, r_eff = 8.0, 1.2 * 8.0
moved = [x / 10 + pull * math.exp(-((x / 10) / r_eff) ** 2) for x in range(-400, 400)]
assert moved == sorted(moved)

from screens.shape_generator_screen import ShapeCanvas, ShapeSpec
spec = ShapeSpec(); spec.generate(["geometric"], 3.0, seed=5)
assert len(spec.shapes) == 66
c = ShapeCanvas(); c.size = (300, 300); c.set_spec(spec); c.set_scale(2.0)
top = spec.shapes[-1]
assert c.nearest(top["cx"] * 300, top["cy"] * 300) is top
x = top["cx"]; c.move_shape(top, 0.1, 0); assert abs(top["cx"] - x - 0.1) < 1e-9

from screens.text_editor_screen import TextEditorScreen
e = TextEditorScreen(name="text_editor")
# the buttons are sorted into categories: one shows at a time, and it can be folded
assert e._options and e._pages["File"].parent is e._panel
e.show_tab("View")
assert e._pages["View"].parent is e._panel and e._pages["File"].parent is None
e.show_tab("View")
assert not e._options and e._panel.height == 0 and e._ed.parent is e._root
e.show_tab("Format")
assert e._options and e._pages["Format"].parent is e._panel

# Ctrl + wheel over the text zooms; the wheel alone does not


class Wheel:
    def __init__(self, button, pos):
        self.button, self.pos, self.x, self.y = button, pos, pos[0], pos[1]


e._ed.pos, e._ed.size = (0, 0), (400, 400)
e._ctrl_held = lambda: True
assert e.on_touch_down(Wheel("scrolldown", (100, 100))) and e._font_sl.value == 110
e.on_touch_down(Wheel("scrollup", (100, 100))); e.on_touch_down(Wheel("scrollup", (100, 100)))
assert e._font_sl.value == 90 and e._ed.font_size == int(e._base_font_size * 0.9)

from core.scroll_input import ScrollInput


class Finger:                                   # a touch, as the box sees one
    def __init__(self, x, y):
        self.x, self.y, self.pos, self.ud, self.grab_current = x, y, (x, y), {}, None
        self.button, self.is_double_tap, self.is_triple_tap = "left", False, False

    def grab(self, w):
        self.grab_current = w

    def ungrab(self, w):
        self.grab_current = None

    def move(self, x, y):
        self.x, self.y, self.pos = x, y, (x, y)
box = ScrollInput(text="\n".join(map(str, range(200))), size=(300, 300), size_hint=(None, None))
box.touch_only = True
from kivy.core.window import Window
Window.add_widget(box)
for i in range(6):
    Clock.tick()
box.scroll_y = 0
t = Finger(100, 100); box.on_touch_down(t); t.move(100, 220); box.on_touch_move(t); box.on_touch_up(t)
assert box.scroll_y > 50 and not box.focus, (box.scroll_y, box.focus)
t = Finger(100, 100); box.on_touch_down(t); box.on_touch_up(t)
assert box.focus
box.focus = False; Window.remove_widget(box)

from core import help_texts
from screens.qr_screen import QRScreen
q = QRScreen(name="qr")
help_texts.show("qr").dismiss()
print("dec 20b fixes OK")
