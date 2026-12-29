# tests/test_learn_resume.py - Learn: leave a lesson and pick it up where you left off.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import learn_core as L

def q(n):
    return {"type": "tf", "q": f"Q{n}?", "answer": True, "explain": "x"}
plan, _ = L.parse_plan(json.dumps({"title": "T", "topic": "t", "level": "beginner", "units": [
    {"title": "U", "lessons": [{"title": "Lesson A", "intro": "- one\n- two", "items": [q(1), q(2), q(3), q(4)]},
                               {"title": "Lesson B", "intro": "", "items": [q(5)]}]}]}))
L.save_plan(plan)

# core: save / get / clear, and rejection of damaged data
st = L.load_progress()
assert L.get_resume(st, plan["id"]) is None
run = {"kind": "lesson", "ui": 0, "li": 0, "title": "Lesson A", "steps": [{"type": "info", "text": "a"}, q(1)],
       "pos": 1, "correct": 0, "total": 1, "records": []}
L.save_resume(st, plan["id"], run)
L.save_progress(st)
st = L.load_progress()
assert L.get_resume(st, plan["id"])["pos"] == 1
assert L.resume_label(L.get_resume(st, plan["id"])) == "Lesson A  (step 2/2)"
assert L.latest_resume(st, [plan])[1]["pos"] == 1
st["plans"][plan["id"]]["resume"]["pos"] = 9
assert L.get_resume(st, plan["id"]) is None                       # position outside the steps
st["plans"][plan["id"]]["resume"] = {"steps": "junk"}
assert L.get_resume(st, plan["id"]) is None
L.clear_resume(st, plan["id"])
L.save_progress(st)
assert L.get_resume(L.load_progress(), plan["id"]) is None

# screen flow
from kivy.core.window import Window
from kivy.clock import Clock
from screens.learn_screen import LearnScreen
sc = LearnScreen(name="learn")
Window.add_widget(sc)
def tick(n=3):
    for _ in range(n): Clock.tick()
tick()
sc._show_plan(L.load_plan(plan["id"]))
sc._start_lesson(0, 0)
tick()
def saved():
    return L.get_resume(L.load_progress(), plan["id"])
assert saved() is None                                            # nothing yet at the first step
sc._quit_lesson()
assert saved() is None                                            # leaving at step 0 saves nothing
sc._start_lesson(0, 0)
sc._next_step(); sc._next_step()                                  # two intro bullets chunk(s) -> into the questions
tick()
r = saved()
assert r and r["pos"] == sc._les["pos"] and r["title"] == "Lesson A", r
# answer the current question, then quit: resume starts at the NEXT question and keeps the record
sc._picked = {True}
sc._check(sc._les["steps"][sc._les["pos"]])
answered_pos = sc._les["pos"]
sc._quit_lesson()
r = saved()
assert r["pos"] == answered_pos + 1 and len(r["records"]) == 1 and r["correct"] == 1, (r["pos"], len(r["records"]))
# the course screen and the home screen both offer Resume
sc._show_plan(L.load_plan(plan["id"]))
def texts(w, out):
    out.append(getattr(w, "text", ""))
    for c in w.children: texts(c, out)
    return out
assert any(t.startswith("Resume:") for t in texts(sc._root, [])), texts(sc._root, [])
sc._show_home()
assert any(t.startswith("Resume:") for t in texts(sc._root, []))
# resuming puts you on that step with the earlier answers still counted
sc._resume_run(saved())
tick()
assert sc._les["pos"] == r["pos"] and len(sc._les["records"]) == 1 and sc._les["correct"] == 1
# finishing the lesson clears the saved run
while sc._les and sc._les["pos"] < len(sc._les["steps"]):
    item = sc._les["steps"][sc._les["pos"]]
    if item["type"] == "info":
        sc._next_step()
    else:
        sc._picked = {True}
        sc._check(item)
        sc._next_step()
    tick(1)
assert saved() is None
print("learn resume OK")
