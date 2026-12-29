# tests/test_learn_match.py - Learn matching-pairs ('match') questions: core rules and the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile, random
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

w = []
it = L._norm_item({"type": "match", "q": "Match", "pairs": [["dog", "pes"], ["cat", "macka"], [3, "tri"]],
                   "explain": "e"}, "x", w)
assert it["pairs"] == [["dog", "pes"], ["cat", "macka"], ["3", "tri"]], it
assert L._norm_item({"type": "match", "q": "q", "pairs": {"a": "1", "b": "2"}}, "x", [])["pairs"] == [["a", "1"], ["b", "2"]]
assert L._norm_item({"type": "match", "q": "q", "pairs": [{"left": "a", "right": "1"}, {"left": "b", "right": "2"}]}, "x", [])
bad = []
assert L._norm_item({"type": "match", "q": "q", "pairs": [["a", "1"]]}, "x", bad) is None and bad       # one pair
assert L._norm_item({"type": "match", "q": "q", "pairs": [["a", "1"], ["b", "1"]]}, "x", []) is None    # same right twice
assert L.check_answer(it, ["pes", "Macka", "tri"])
assert not L.check_answer(it, ["macka", "pes", "tri"]) and not L.check_answer(it, ["pes", None, "tri"])
assert L.answer_text(it) == "dog = pes; cat = macka; 3 = tri"
assert L.given_text(it, ["macka", None, "tri"]) == "dog = macka; cat = ?; 3 = tri"
assert "dog" in L.hint_text(it, 1) and "cat" in L.hint_text(it, 2)
assert "left" in L.how_to_answer(it)
for i in range(20):
    r = L.match_rights(it, random.Random(i))
    assert sorted(r) == ["macka", "pes", "tri"] and r != ["pes", "macka", "tri"]
assert '"type": "match"' in L.build_prompt("x")
plan, _w = L.parse_plan(json.dumps({"title": "M", "units": [{"title": "U", "lessons": [
    {"title": "L", "intro": "", "items": [{"type": "match", "q": "Match", "pairs": [["a", "1"], ["b", "2"], ["c", "3"]]}]}]}]}))
assert '"type": "match"' in L.build_expand_prompt(plan)

# ---- screen
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from screens import learn_screen as ls
def tick(n=4):
    for _ in range(n): Clock.tick()
L.save_plan(plan)
sc = ls.LearnScreen(name="learn")
Window.add_widget(sc); tick()
sc._show_plan(L.load_plan(plan["id"]))
sc._start_lesson(0, 0); tick()
item = sc._les["steps"][sc._les["pos"]]
assert item["type"] == "match" and len(sc._m_lbtn) == 3 and len(sc._m_rbtn) == 3
R = {t: i for i, t in enumerate(sc._m_right)}
sc._m_tap("L", 0); sc._m_tap("R", R["2"])                 # a -> 2 (wrong)
assert sc._m_pairs == {0: R["2"]}
sc._m_tap("R", R["2"]); assert sc._m_pairs == {}          # tapping a pair undoes it
sc._m_tap("R", R["1"]); sc._m_tap("L", 0)                 # right first, then left, works too
sc._m_tap("L", 1); sc._m_tap("R", R["2"])
sc._check(item)
assert not sc._locked and "every" in sc._feedback.text     # c is not matched yet
sc._m_tap("L", 2); sc._m_tap("R", R["3"])
assert sc._match_given() == ["1", "2", "3"]
sc._check(item)
assert sc._locked and sc._les["records"][-1]["ok"] and sc._les["correct"] == 1
assert sc._m_lbtn[0].background_color == list(ls.GOOD)
print("learn match OK")
