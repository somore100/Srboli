# tests/test_learn_settings.py - Learn course settings: expand and edit keep progress. Kivy for the screen part.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

def lesson(t):
    return {"title": t, "intro": "- a", "items": [{"type": "tf", "q": f"{t}?", "answer": True, "explain": "x"}]}
plan, _ = L.parse_plan(json.dumps({"title": "Py", "topic": "python", "level": "beginner",
                                   "units": [{"title": "Start", "lessons": [lesson("one")]}]}))
assert plan["mode"] == "lesson"
L.save_plan(plan)
st = L.load_progress()
L.record_lesson(st, plan["id"], 0, 0, 1, 1); L.save_progress(st)

# prompt carries the outline and the counts
pr = L.build_expand_prompt(plan, 2, 4)
assert "Unit 1: Start" in pr and "  - one" in pr and "Write 2 NEW unit(s) of 4 lessons" in pr
assert "Write 5 NEW unit(s) of 8" in L.build_expand_prompt(plan, 99, 99)

# merging: new units added, duplicate titles skipped, id (and so progress) kept
reply = '```json\n{"units": [{"title": "More", "lessons": [%s]}, {"title": "start", "lessons": [%s]}]}\n```' % (
    json.dumps(lesson("two")), json.dumps(lesson("dup")))
new, n, warns = L.merge_units(plan, reply)
assert n == 1 and [u["title"] for u in new["units"]] == ["Start", "More"], new["units"]
assert new["id"] == plan["id"] and new["mode"] == "course"
assert len(plan["units"]) == 1                                  # the original is untouched
try:
    L.merge_units(plan, '{"units": [{"title": "Start", "lessons": [%s]}]}' % json.dumps(lesson("x")))
    raise SystemExit("duplicate-only reply should fail")
except ValueError:
    pass
L.save_plan(new)
assert L.load_plan(plan["id"])["units"][1]["title"] == "More"
assert L.lesson_done(L.load_progress(), plan["id"], 0, 0)       # progress survived

# editing keeps the id even though the content (and so the hash) changed
text = L.plan_to_text(new)
assert '"id"' not in text
edited, _ = L.replace_plan(new, text.replace("Py", "Python Basics", 1))
assert edited["id"] == plan["id"] and edited["title"] == "Python Basics"
try:
    L.replace_plan(new, "{ not json")
    raise SystemExit("bad edit should fail")
except ValueError:
    pass

# the screen opens the settings popups
from kivy.core.window import Window
from kivy.clock import Clock
from screens.learn_screen import LearnScreen
sc = LearnScreen(name="learn")
Window.add_widget(sc)
for _ in range(5): Clock.tick()
sc._show_plan(L.load_plan(plan["id"]))
for fn in (sc._settings_popup, sc._expand_popup, sc._edit_popup):
    fn(L.load_plan(plan["id"]))
    for _ in range(3): Clock.tick()
print("learn settings OK")

# a popup keeps clear of the keyboard: shortened and anchored at the top while a box has focus
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput
from core.keyboard_inset import PopupLift
ti = TextInput()
pop = Popup(title="x", content=ti, size_hint=(0.95, 0.9))
kb = [0]
lift = PopupLift(pop, ti, height_fn=lambda: kb[0], window_height=lambda: 2000)
pop.open()
for _ in range(2): Clock.tick()
assert tuple(pop.size_hint) == (0.95, 0.9)
kb[0] = 800
ti.focus = True
lift._tick(0)
assert pop.size_hint_y is None and pop.height == 2000 - 800 - 40 and pop.pos_hint["top"] == 1, (pop.size_hint, pop.height, pop.pos_hint)
ti.focus = False
kb[0] = 0
lift._tick(0)
assert tuple(pop.size_hint) == (0.95, 0.9) and "top" not in pop.pos_hint, (pop.size_hint, pop.pos_hint)
pop.dismiss()
print("popup lift OK")
