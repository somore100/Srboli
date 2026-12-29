# The shape assistant on shaky strokes, pages that survive a restart, and hold-to-tidy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math
import os
import random
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import drawing_core as d                       # noqa: E402
from core import shape_assist as sa                      # noqa: E402


def stroke(corners, rng, shake=2.5, step=6):
    out = []
    for a, b in zip(corners, corners[1:]):
        n = max(2, int(math.dist(a, b) / step))
        for i in range(n):
            t = i / n
            out.append((a[0] + (b[0] - a[0]) * t + rng.uniform(-shake, shake),
                        a[1] + (b[1] - a[1]) * t + rng.uniform(-shake, shake)))
    out.append(corners[-1])
    return out


def oval(cx, cy, a, b, rng):
    start = rng.uniform(0, 6.28)
    return [(cx + a * math.cos(start + i / 60 * 6.2) + rng.uniform(-2, 2),
             cy + b * math.sin(start + i / 60 * 6.2) + rng.uniform(-2, 2)) for i in range(61)]


wrong = []
for seed in range(40):
    rng = random.Random(seed)
    shapes = {
        "line": stroke([(20, 30), (220, 34)], rng),
        "arrow": stroke([(20, 100), (220, 100), (190, 82), (220, 100), (190, 118)], rng),
        "box": stroke([(120, 50), (260, 50), (260, 150), (40, 150), (40, 50), (118, 50)], rng),
        "circle": oval(150, 150, 70, 72, rng),
        "oval": oval(150, 150, 110, 55, rng),
        "triangle": stroke([(150, 40), (240, 180), (60, 180), (150, 40)], rng),
        "four-sided shape": stroke([(150, 40), (240, 120), (150, 200), (60, 120), (150, 40)], rng),
    }
    for want, points in shapes.items():
        got = sa.recognise(points)
        if (got or {}).get("kind") != want:
            wrong.append((seed, want, got and got["kind"]))
assert len(wrong) <= 8, (len(wrong), wrong)             # at least 272 of 280
assert sa.recognise([(0, 0), (4, 6), (8, 2), (10, 9)]) is None          # small: writing
assert sa.recognise(stroke([(0, 0), (40, 90), (80, 0), (120, 90), (160, 0)], random.Random(1))) is None
level = sa.recognise(stroke([(20, 30), (220, 36)], random.Random(2), shake=0))
assert abs(level["points"][0][1] - level["points"][1][1]) < 0.01        # nearly flat -> flat
shaky = stroke([(0, 0), (200, 0)], random.Random(3), shake=4)
calm = sa.smooth(shaky)
assert calm[0] == shaky[0] and calm[-1] == shaky[-1]
assert sum(abs(y) for _x, y in calm) < sum(abs(y) for _x, y in shaky) * 0.7

# pages come back as they were; a broken file is set aside, never written over
path = os.path.join(tempfile.mkdtemp(), "n.json")
page = d.Drawing((300, 200), bg=(0, 0, 0))
page.begin("brush", (255, 0, 0), 5, False, (10, 10))
page.move((50, 60))
page.end()
page.clear()
page.begin("eraser", None, 9, False, (500, 20))
page.end()
d.save_pages(path, [page, d.Drawing()], 1)
pages, current = d.load_pages(path)
assert current == 1 and len(pages) == 2 and pages[0].strokes == page.strokes and pages[0].bg == (0, 0, 0)
assert pages[0].render().size[0] >= 500                  # nothing cut off
with open(path, "w") as f:
    f.write('{"pages": [{"nonsense": 1}], "current": 0}')
assert d.load_pages(path) is None and not os.path.exists(path)
assert any(".corrupt-" in n for n in os.listdir(os.path.dirname(path)))

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("shape assist: OK (screen part needs a display)")
    sys.exit(0)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from screens.drawing_screen import DrawingScreen         # noqa: E402


class T:
    def __init__(self, pos):
        self.pos, self.grab_current = pos, None

    x = property(lambda self: self.pos[0])
    y = property(lambda self: self.pos[1])

    def grab(self, w):
        self.grab_current = w

    def ungrab(self, w):
        self.grab_current = None


def screen():
    sc = DrawingScreen()
    Window.add_widget(sc)
    sc.size = Window.size
    for _ in range(5):
        Clock.tick()
    return sc


sc = screen()
c = sc.canvas_w
corners = [(20, 20), (160, 20), (160, 120), (20, 120), (20, 22)]
points = [(c.x + x, c.y + y) for x, y in stroke(corners, random.Random(4), shake=1.5)]
touch = T(points[0])
c.on_touch_down(touch)
for p in points[1:]:
    touch.pos = p
    c.on_touch_move(touch)
assert c.drawing.live["tool"] == "brush" and c._hold is not None
assert c.tidy_shape() and "clean box" in sc.status.text  # what the hold timer calls
touch.pos = (c.x + 300, c.y + 300)
c.on_touch_move(touch)                                   # moving on changes nothing now
c.on_touch_up(touch)
assert [s["tool"] for s in c.drawing.strokes] == ["rect"] and c._hold is None
sc.toggle_assist()                                       # off: no timer, the stroke stays raw
touch = T(points[0])
c.on_touch_down(touch)
for p in points[1:]:
    touch.pos = p
    c.on_touch_move(touch)
assert c._hold is None
c.on_touch_up(touch)
assert c.drawing.strokes[-1]["tool"] == "brush" and len(c.drawing.strokes[-1]["points"]) > 20
sc.new_page()
sc.on_leave()
again = screen()
assert len(again.pages) == 2 and again.page == 1 and len(again.pages[0].strokes) == 2
assert again.page_label.text == "Page 2/2"
print("shape assist: OK")
