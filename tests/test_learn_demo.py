# tests/test_learn_demo.py - the built-in demo course parses cleanly, uses every kind of
# lesson part, and each lesson can be played to the end on screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L
from core import demo_course

plan, warns = L.parse_plan(json.dumps(demo_course.COURSE))
assert not warns, warns
items = [i for u in plan["units"] for l in u["lessons"] for i in l["items"]]
assert {i["type"] for i in items} == set(L.ITEM_TYPES)
assert {i["diagram"]["kind"] for i in items if "diagram" in i} == set(L.DIAGRAM_KINDS)
for key in ("reveal", "slider", "if_wrong"):
    assert any(key in i for i in items), key
# nothing was silently dropped while checking
assert sum(len(l["items"]) for u in demo_course.COURSE["units"] for l in u["lessons"]) == len(items)
assert sum("slider" in i for i in items) == 2 and sum("diagram" in i for i in items) == 4

from kivy.core.window import Window
from screens import learn_screen as ls
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
sc._show_home()
add = [w for w in sc.walk() if getattr(w, "text", "").startswith("Add demo course")]
assert len(add) == 1
add[0].dispatch("on_release")
assert [p["title"] for p in L.list_plans()] == [demo_course.TITLE]
assert not [w for w in sc.walk() if getattr(w, "text", "").startswith("Add demo course")]
sc._show_plan(L.list_plans()[0])
for ui, unit in enumerate(plan["units"]):
    for li in range(len(unit["lessons"])):
        sc._show_plan(L.list_plans()[0])
        sc._start_lesson(ui, li)
        total = len(sc._les["steps"])
        for _ in range(total):
            sc._next_step()                      # draws every step, then the results page
        assert sc._les is None or sc._les["pos"] >= total
print("learn demo course OK")
