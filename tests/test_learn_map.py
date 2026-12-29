# tests/test_learn_map.py - knowledge maps: unlocking, growing and the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import demo_map
from core import learn_core as L

plan, warns = L.parse_plan(json.dumps(demo_map.COURSE))
assert not warns, warns
assert plan["mode"] == "map"
st = {"xp": 0, "streak": 0, "last_day": "", "plans": {}}


def states():
    return {l["title"]: L.lesson_state(st, plan, ui, li)
            for ui, u in enumerate(plan["units"]) for li, l in enumerate(u["lessons"])}


s = states()
# two separate starting points, everything else waits
assert [t for t, v in s.items() if v == "current"] == [demo_map.INTRO, demo_map.CHANCE], s
assert list(s.values()).count("locked") == 4

L.record_lesson(st, plan["id"], 0, 0, 2, 2)                 # the introduction
assert L.unlocked_by(st, plan, 0, 0) == ["Vectors"]         # tokens still need maths
assert states()["Token prediction"] == "locked"
assert L.missing_for(st, plan, plan["units"][0]["lessons"][2]) == [demo_map.CHANCE]
L.record_lesson(st, plan["id"], 1, 0, 2, 2)                 # probability
assert L.unlocked_by(st, plan, 1, 0) == ["Token prediction"]

# finishing in unlock order completes the whole map
for _ in range(10):
    nxt = L.next_lesson(st, plan)
    if nxt is None:
        break
    assert states()[plan["units"][nxt[0]]["lessons"][nxt[1]]["title"]] == "current"
    L.record_lesson(st, plan["id"], *nxt, 1, 1)
assert L.next_lesson(st, plan) is None and set(states().values()) == {"done"}

pos = L.map_layout(plan)
assert pos["rows"] == 4 and len(pos["nodes"]) == 6 and len(pos["edges"]) == 6
assert all(pos["nodes"][a]["row"] < pos["nodes"][b]["row"] for a, b in pos["edges"])
spots = [(n["row"], n["x"]) for n in pos["nodes"]]
assert len(set(spots)) == len(spots)

# circles and unknown names never leave a lesson locked for good
q = [{"type": "tf", "q": "?", "answer": True}]
bad, warns = L.parse_plan(json.dumps({"units": [{"lessons": [
    {"title": "A", "items": q, "requires": ["b"]},
    {"title": "B", "items": q, "requires": ["A", "Nothing"]},
    {"title": "C", "items": q, "requires": "c"}]}]}))
assert len(warns) == 3 and L.next_lesson(st, bad) is not None, warns
assert sum(1 for l in bad["units"][0]["lessons"] if "requires" in l) == 1

# one lesson grows into a map
one, _ = L.parse_plan(json.dumps({"title": "AI", "units": [{"title": "AI", "lessons": [
    {"title": "Introduction", "items": q}]}]}))
assert one["mode"] == "lesson" and '"requires"' in L.build_expand_prompt(one)
grown, added, warns = L.merge_units(one, json.dumps({"units": [
    {"title": "AI", "lessons": [{"title": "Vectors", "items": q, "requires": ["Introduction"]},
                                {"title": "Introduction", "items": q}]},
    {"title": "Maths", "lessons": [{"title": "Odds", "items": q, "requires": ["Vectors"]}]}]}))
assert grown["mode"] == "map" and grown["id"] == one["id"] and added == 2 and not warns, warns
assert [l["title"] for l in grown["units"][0]["lessons"]] == ["Introduction", "Vectors"]
again, warns = L.replace_plan(grown, L.plan_to_text(grown))
assert again["units"] == grown["units"] and not warns
assert "requires" in L.build_prompt("x", mode="map")

# the screen (skipped without a display)
if os.environ.get("DISPLAY"):
    import app_data
    app_data._APP_DIR = tempfile.mkdtemp()
    from kivy.clock import Clock
    from screens.learn_screen import LearnScreen

    scr = LearnScreen()
    scr._add_demo(demo_map)
    saved = L.list_plans()[0]
    scr._show_plan(saved)
    Clock.tick()
    from kivy.core.window import Window
    Window.add_widget(scr)                      # drawing it must not break
    for _ in range(3):
        Clock.tick()
        Window.dispatch("on_draw")
    m = scr._map
    assert len(m.buttons) == 6 and m.states.count("current") == 2
    toasts, started = [], []
    scr._toast = toasts.append
    scr._start_lesson = lambda ui, li: started.append((ui, li))
    m.buttons[1].dispatch("on_release")         # Vectors: locked
    m.buttons[0].dispatch("on_release")
    assert demo_map.INTRO in toasts[0] and started == [(0, 0)], (toasts, started)

print("learn map: OK")
