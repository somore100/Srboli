# tests/test_learn_diagram.py - Learn diagrams: checking (core) and drawing (screen).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

nd = L.norm_diagram
assert nd({"kind": "flow", "nodes": ["a", "b", "c"]}) == {"kind": "flow", "nodes": ["a", "b", "c"]}
assert nd({"kind": "flow", "nodes": ["only one"]}) is None
assert len(nd({"kind": "flow", "nodes": list("abcdefghij")})["nodes"]) == 6
assert nd({"kind": "bars", "labels": ["x", "y", "z"], "values": [1, "2.5", "bad"]})["values"] == [1.0, 2.5]
assert nd({"kind": "bars", "labels": ["x"], "values": [1]}) is None
assert nd({"kind": "table", "rows": [["h1", "h2", "h3"], ["a", "b"]]})["rows"][1] == ["a", "b", ""]
assert nd({"kind": "numberline", "min": 0, "max": 10, "marks": [3, 11, "x"]})["marks"] == [3.0]
assert nd({"kind": "numberline", "min": 5, "max": 5}) is None
assert nd({"kind": "spaceship"}) is None and nd("flow") is None and nd(None) is None
assert len(nd({"kind": "flow", "nodes": ["x" * 99, "y"]})["nodes"][0]) == 24
it = L._norm_item({"type": "info", "text": "t", "diagram": {"kind": "flow", "nodes": ["a", "b"]}}, "x", [])
assert it["diagram"]["kind"] == "flow"
q = L._norm_item({"type": "tf", "q": "q", "answer": True, "diagram": {"kind": "nope"}}, "x", [])
assert "diagram" not in q                                  # a broken diagram is just left out
assert '"diagram"' in L.build_prompt("x")

from kivy.core.window import Window
from kivy.clock import Clock
from screens import learn_screen as ls
from screens.learn_diagram import DiagramView
for d in ({"kind": "flow", "nodes": ["a", "b", "c", "d", "e", "f"]},
          {"kind": "bars", "labels": ["a", "b"], "values": [-3, 4]},
          {"kind": "table", "rows": [["a", "b"], ["c", "d"]]},
          {"kind": "numberline", "min": 0, "max": 1000, "marks": [250]}):
    v = DiagramView(nd(d))
    for w in (340, 900):
        v.width = w; v.redraw(); v.redraw()        # the first pass may only fix the height
    assert len(v.canvas.children) > 3, d
plan, _ = L.parse_plan(json.dumps({"title": "D", "units": [{"title": "U", "lessons": [
    {"title": "L", "intro": "", "items": [
        {"type": "info", "text": "- see", "diagram": {"kind": "bars", "labels": ["a", "b"], "values": [1, 2]}},
        {"type": "tf", "q": "q", "answer": True, "diagram": {"kind": "flow", "nodes": ["a", "b"]}}]}]}]}))
L.save_plan(plan)
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
sc._show_plan(L.load_plan(plan["id"])); sc._start_lesson(0, 0)
assert any(isinstance(w, DiagramView) for w in sc.walk())
sc._next_step()
assert any(isinstance(w, DiagramView) and w.d["kind"] == "flow" for w in sc.walk())
print("learn diagram OK")
