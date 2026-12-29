# tests/test_learn_branch.py - Learn branching: a wrong answer opens the question's
# "if_wrong" extra-help steps right away (not scored), then the lesson goes on.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

q = {"type": "choice", "q": "2+2?", "options": ["3", "4"], "answer": 1, "explain": "e",
     "if_wrong": [{"type": "info", "text": "- Count two, then two more."},
                  {"type": "tf", "q": "2+2 is 4", "answer": True,
                   "if_wrong": [{"type": "info", "text": "no nesting"}]},
                  {"type": "nonsense"}, {"type": "info", "text": "3"}, {"type": "info", "text": "4"}]}
w = []
it = L._norm_item(q, "x", w)
assert len(it["if_wrong"]) == 3 and "if_wrong" not in it["if_wrong"][1], it["if_wrong"]
assert any("nonsense" in m for m in w)
assert "if_wrong" not in L._norm_item({"type": "tf", "q": "q", "answer": True}, "x", [])
bs = L.branch_steps(it)
assert all(b["_branch"] and b["_first"] is False for b in bs)
assert '"if_wrong"' in L.build_prompt("x")

plan, _ = L.parse_plan(json.dumps({"title": "B", "units": [{"title": "U", "lessons": [
    {"title": "L", "intro": "", "items": [q, {"type": "tf", "q": "Sky is blue", "answer": True}]}]}]}))

from kivy.core.window import Window
from kivy.clock import Clock
from screens import learn_screen as ls
L.save_plan(plan)
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
sc._show_plan(L.load_plan(plan["id"])); sc._start_lesson(0, 0)
s = sc._les
item = s["steps"][s["pos"]]
sc._pick(item, 0); sc._check(item)                      # wrong
kinds = [(st["type"], bool(st.get("_branch"))) for st in s["steps"]]
assert kinds[1:4] == [("info", True), ("tf", True), ("info", True)], kinds
assert kinds[4] == ("tf", False) and kinds[-1] == ("choice", False)   # lesson goes on, then the retry
sc._next_step()
assert "Extra help" in "".join(w.text for w in sc.walk() if hasattr(w, "text") and isinstance(w.text, str))
sc._next_step()                                          # the easier tf question
b = s["steps"][s["pos"]]
sc._pick(b, True); sc._check(b)
assert s["correct"] == 0 and len([r for r in s["records"] if r["first"]]) == 1   # extra help is not scored
# right first time: no branch
sc._start_lesson(0, 0); s = sc._les; item = s["steps"][0]
sc._pick(item, 1); sc._check(item)
assert not any(st.get("_branch") for st in s["steps"])
print("learn branch OK")
