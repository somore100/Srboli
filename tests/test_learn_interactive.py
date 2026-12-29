# tests/test_learn_interactive.py - interactive lesson parts (tap cards, build-up diagrams,
# slider graph) and the changes-only "Improve lessons" editing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L
from core import math_steps_core as ms

cards = [{"label": "What is x?", "text": "- A letter for a number."}, {"label": "Why?", "text": "- So."},
         {"label": "", "text": "dropped"}, "junk"]
assert len(L.norm_reveal(cards)) == 2 and L.norm_reveal(cards[:1]) is None and L.norm_reveal("x") is None
sl = {"expr": "y = a x^2 + 1", "var": "a", "min": -2, "max": 2, "start": 9, "x": [-3, 3]}
n = L.norm_slider(sl)
assert n["expr"] == "a x^2 + 1" and n["start"] == 2 and n["x"] == [-3, 3], n
assert L.norm_slider(dict(sl, expr="a*b*x")) is None and L.norm_slider(dict(sl, var="x")) is None
assert L.norm_slider(dict(sl, min=3)) is None and L.norm_slider(dict(sl, expr="__import__('os')")) is None
node = ms.parse_expr("sqrt(x) + a/x")
assert L.eval_graph(node, {"x": 4, "a": 8}) == 4 and L.eval_graph(node, {"x": 0, "a": 1}) is None
assert L.eval_graph(node, {"x": -1, "a": 1}) is None
assert L.eval_graph(ms.parse_expr("x^999"), {"x": 9}) is None
assert L.norm_diagram({"kind": "flow", "nodes": ["a", "b"], "animate": True})["animate"]
assert "animate" not in L.norm_diagram({"kind": "numberline", "min": 0, "max": 1, "animate": True})
assert '"reveal"' in L.build_prompt("x") and '"slider"' in L.build_prompt("x")

plan, _ = L.parse_plan(json.dumps({"title": "I", "units": [{"title": "U", "lessons": [
    {"title": "A", "intro": "", "items": [{"type": "info", "text": "- one"},
                                          {"type": "tf", "q": "old", "answer": True}]},
    {"title": "B", "intro": "", "items": [{"type": "tf", "q": "keep", "answer": False}]}]}]}))
p = L.build_improve_prompt(plan, "add cards")
assert "Lesson 1.2: B" in p and '  2. {"type":"tf"' in p and "add cards" in p and "Do NOT send the course back" in p
reply = {"changes": [
    {"lesson": "1.1", "item": 2, "replace": {"type": "tf", "q": "new", "answer": True}},
    {"lesson": "1.1", "after": 0, "add": {"type": "info", "text": "- first", "reveal": cards}},
    {"lesson": "1.1", "after": 2, "add": {"type": "info", "text": "- last", "slider": sl}},
    {"lesson": "9.9", "item": 1, "replace": {"type": "info", "text": "x"}},
    {"lesson": "1.2", "item": 5, "replace": {"type": "info", "text": "x"}},
    {"lesson": "0.1", "item": 1, "replace": {"type": "info", "text": "x"}}]}
new, count, lessons, warns = L.apply_changes(plan, "Sure!\n```json\n" + json.dumps(reply) + "\n```")
items = new["units"][0]["lessons"][0]["items"]
assert [i.get("text") or i.get("q") for i in items] == ["- first", "- one", "new", "- last"], items
assert count == 3 and lessons == [(0, 0)] and len(warns) == 3 and new["id"] == plan["id"]
assert new["units"][0]["lessons"][1] == plan["units"][0]["lessons"][1]
assert len(plan["units"][0]["lessons"][0]["items"]) == 2                  # the original is untouched
for bad in ('{"units": []}', '{"changes": []}', '{"changes": [{"lesson": "7.7", "item": 1}]}', "hi"):
    try:
        L.apply_changes(plan, bad); raise SystemExit("accepted " + bad)
    except ValueError:
        pass
# progress stays; only a half-finished run of a changed lesson is dropped
st = L.load_progress()
L.record_lesson(st, plan["id"], 0, 1, 1, 1)
run = {"kind": "lesson", "ui": 0, "li": 0, "title": "A", "steps": [{"type": "info", "text": "t"}],
       "pos": 0, "correct": 0, "total": 0, "records": []}
L.save_resume(st, plan["id"], run)
assert not L.forget_changed_resume(st, plan["id"], [(0, 1)]) and L.get_resume(st, plan["id"])
assert L.forget_changed_resume(st, plan["id"], [(0, 0)]) and not L.get_resume(st, plan["id"])
assert st["plans"][plan["id"]]["done"] == {"0.1": 100}
L.save_progress(st)

from kivy.core.window import Window
from kivy.clock import Clock
from screens import learn_screen as ls
from screens import learn_widgets as lw
new["units"][0]["lessons"][0]["items"].append(
    {"type": "info", "text": "- build", "diagram": {"kind": "bars", "labels": ["a", "b", "c"],
                                                    "values": [1, -2, 3], "animate": True}})
L.save_plan(new)
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
sc._show_plan(L.load_plan(new["id"])); sc._start_lesson(0, 0)
find = lambda cls: [w for w in sc.walk() if isinstance(w, cls)]
rc = find(lw.RevealCards)[0]
rc.toggle(0); assert rc.opened == {0} and rc.buttons[0].text.startswith("-")
rc.toggle(0); assert rc.buttons[0].text.startswith("+")
sc._next_step(); sc._next_step()                  # "- one", then the tf question
s = sc._les; sc._pick(s["steps"][s["pos"]], True); sc._check(s["steps"][s["pos"]]); sc._next_step()
g = find(lw.SliderGraph)[0]
top = lambda: max(y for _x, y in g.graph.points(g.graph.value) if y is not None)
g.slider.value = 1; a = top(); g.slider.value = 2
assert top() > a and "a = 2" in g.formula.text
g.graph.size = (300, 190); g.graph.redraw(); assert len(g.graph.canvas.children) > 5
sc._next_step()
d = find(lw.SteppedDiagram)[0]
assert d.view.shown == 1 and "1 of 3" in d.btn.text
d.view.size = (320, d.view.height); d.view.redraw()
d.btn.dispatch("on_release"); d.btn.dispatch("on_release")
assert d.view.shown == 3 and d.btn.text == "Start over" and d.view._alpha(0) == 1
d.btn.dispatch("on_release"); assert d.view.shown == 1 and d.view._alpha(2) == 0
for dg in ({"kind": "flow", "nodes": ["a", "b", "c"]}, {"kind": "table", "rows": [["h", "i"], ["1", "2"], ["3", "4"]]}):
    w = lw.SteppedDiagram(L.norm_diagram(dict(dg, animate=True)))
    for _ in range(4):
        w.view.size = (340, w.view.height); w.view.redraw(); w.view.step()
# the course settings popup, then applying a pasted reply
sc._show_plan(L.load_plan(new["id"]))
sc._improve_popup(L.load_plan(new["id"]))
sc._apply_changes(L.load_plan(new["id"]), L.apply_changes(L.load_plan(new["id"]), json.dumps(
    {"changes": [{"lesson": "1.2", "item": 1, "replace": {"type": "tf", "q": "changed", "answer": True}}]})))
assert L.load_plan(new["id"])["units"][0]["lessons"][1]["items"][0]["q"] == "changed"
print("learn interactive OK")
