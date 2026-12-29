# tests/test_learn_order.py - Learn word-bank ('order') questions: core rules and the tap-to-build screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile, random
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

# ---- core
warns = []
it = L._norm_item({"type": "order", "q": "Translate", "answer": "our brothers and sisters",
                   "extra": ["language", "big"], "alts": ["our sisters and brothers"], "explain": "e"}, "x", warns)
assert it["answer"] == ["our", "brothers", "and", "sisters"] and it["extra"] == ["language", "big"]
assert it["alts"] == [["our", "sisters", "and", "brothers"]]
assert L.check_answer(it, ["our", "brothers", "and", "sisters"])
assert L.check_answer(it, ["Our", "Brothers", "and", "sisters."])          # case and end punctuation ignored
assert L.check_answer(it, ["our", "sisters", "and", "brothers"])           # an accepted alternative
assert not L.check_answer(it, ["brothers", "our", "and", "sisters"]) and not L.check_answer(it, [])
assert not L.check_answer(it, ["our", "brothers", "and"])
assert L.answer_text(it) == "our brothers and sisters"
assert L.given_text(it, ["a", "b"]) == "a b" and L.given_text(it, []) == "(nothing)"
for _ in range(20):
    bank = L.word_bank(it, random.Random(_))
    assert sorted(bank) == sorted(it["answer"] + it["extra"]) and bank[:4] != it["answer"]
bad = []
assert L._norm_item({"type": "order", "q": "q", "answer": ["one"]}, "x", bad) is None and bad
assert L._norm_item({"type": "order", "q": "q", "answer": ["a", "b"]}, "x", [])["extra"] == []
plan, w = L.parse_plan(json.dumps({"title": "T", "units": [{"title": "U", "lessons": [
    {"title": "L", "intro": "", "items": [{"type": "order", "q": "Order", "answer": ["a", "b", "c"]}]}]}]}))
assert plan["units"][0]["lessons"][0]["items"][0]["type"] == "order"
assert '"type": "order"' in L.build_prompt("x") and '"type": "order"' in L.build_expand_prompt(plan)
items, _ = L.parse_items('{"items": [{"type": "order", "q": "q", "answer": ["x", "y"]}]}')
assert items[0]["type"] == "order"

# ---- screen
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from screens import learn_screen as ls
def tick(n=4):
    for _ in range(n): Clock.tick()

flow = ls.FlowLayout()
host_w = 300
flow.width = host_w; flow.pos = (0, 0)
for t in ("aaaa", "bbbb", "cccc", "dddd", "eeee", "ffff"):
    b = ls._word_btn(t, lambda: None); b.width = 110
    flow.add_widget(b)
flow.do_layout(); flow.do_layout()
ys = sorted({round(c.y) for c in flow.children})
assert len(ys) == 3, ys                                   # six 110-wide words wrap onto 3 rows of two
assert all(c.right <= host_w + 0.5 for c in flow.children)
assert flow.height > 0

L.save_plan(plan)
sc = ls.LearnScreen(name="learn")
Window.add_widget(sc); tick()
sc._show_plan(L.load_plan(plan["id"]))
sc._start_lesson(0, 0)
tick()
item = sc._les["steps"][sc._les["pos"]]
assert item["type"] == "order"
assert len(sc._bank_btns) == 3 and len(sc._answer_flow.children) == 0
words = sc._bank
idx = {w: i for i, w in enumerate(words)}
sc._tap_bank(idx["b"]); sc._tap_bank(idx["a"])           # wrong order so far
assert sc._order_words() == ["b", "a"] and sc._bank_btns[idx["b"]].disabled
sc._untap(idx["b"], sc._answer_flow.children[-1])          # tap the first chosen word to take it back
assert sc._order_words() == ["a"] and not sc._bank_btns[idx["b"]].disabled
sc._tap_bank(idx["b"]); sc._tap_bank(idx["c"])
assert sc._order_words() == ["a", "b", "c"]
sc._check(item)
assert sc._locked and sc._les["records"][-1]["ok"] and sc._les["correct"] == 1
sc._tap_bank(idx["a"])                                    # locked: no change
assert sc._order_words() == ["a", "b", "c"]
sc._next_step(); tick()
print("learn order OK")
