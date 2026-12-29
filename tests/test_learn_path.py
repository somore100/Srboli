# Learn's paths: lessons of a course joined by lines, courses joined in an order you choose.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L                         # noqa: E402

plans = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
st = {}
assert [p["id"] for p in L.ordered_plans(st, plans)] == ["a", "b", "c"]
L.move_course_up(st, plans, "c")
assert [p["id"] for p in L.ordered_plans(st, plans)] == ["a", "c", "b"]
L.move_course_up(st, plans, "a")                          # already first
assert [p["id"] for p in L.ordered_plans(st, plans + [{"id": "new"}])] == ["a", "c", "b", "new"]

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("learn path: screen part skipped (needs a display)")
    sys.exit(0)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from kivy.graphics import Line                           # noqa: E402
from core import demo_course, demo_map                   # noqa: E402
from screens.learn_path import PathRow                   # noqa: E402
from screens.learn_screen import LearnScreen             # noqa: E402


def tick(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        Clock.tick()
        time.sleep(0.01)


sc = LearnScreen(name="learn")
Window.add_widget(sc)
sc._show_home()
sc._add_demo(demo_course)
sc._add_demo(demo_map)
sc._show_home()
tick()


def lines():
    return [i for i in sc._lines.group.children if isinstance(i, Line)]


assert len(lines()) == 1                                  # two courses, one line between
first = L.ordered_plans(L.load_progress(), L.list_plans())[0]["title"]
next(w for w in sc.walk() if getattr(w, "text", "") == "^" and not w.disabled).dispatch("on_release")
tick()
assert L.ordered_plans(L.load_progress(), L.list_plans())[0]["title"] != first

plan = next(p for p in L.list_plans() if p.get("mode") != "map")
sc._show_plan(plan)
tick()
rows = [w for w in sc.walk() if isinstance(w, PathRow)]
steps = sum(len(u["lessons"]) + 1 for u in plan["units"])
assert len(rows) == steps and len(lines()) == steps - len(plan["units"])
for r in rows:                                            # titles never under the line
    assert r.title.right <= r.node.x or r.title.x >= r.node.right
    assert r.title.width > 60, r.title.width
print("learn path: OK")
