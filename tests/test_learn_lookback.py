# tests/test_learn_lookback.py - rereading earlier steps of a lesson (button and
# swipe) without changing it, and the recap after a lesson.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.label import Label
from core import learn_core as L
from core import demo_course
from screens import learn_screen as ls

plan, _ = L.parse_plan(json.dumps(demo_course.COURSE))
L.save_plan(plan)
sc = ls.LearnScreen(name="learn"); Window.add_widget(sc)
texts = lambda: " | ".join(w.text for w in sc.walk() if isinstance(w, Label))
press = lambda t: [w for w in sc.walk() if getattr(w, "text", "") == t][0].dispatch("on_release")

sc._show_plan(L.load_plan(plan["id"])); sc._start_lesson(0, 0)
assert [w for w in sc.walk() if getattr(w, "text", "") == "<"][0].disabled   # nothing earlier yet
while sc._les["steps"][sc._les["pos"]]["type"] != "choice":
    sc._next_step()
item = sc._les["steps"][sc._les["pos"]]
sc._pick(item, item["answer"]); sc._check(item)          # answered, not continued
before = (sc._les["pos"], len(sc._les["records"]), sc._les["correct"], list(sc._root.children))
press("<")
assert "Looking back" in texts() and sc._peek == sc._les["pos"] - 1
press("Back to where I was")
assert (sc._les["pos"], len(sc._les["records"]), sc._les["correct"], list(sc._root.children)) == before
assert "Correct!" in texts()

sc._swipe(-dp(200), 0)                                    # right to left: earlier
assert sc._peek == sc._les["pos"] - 1
sc._swipe(dp(200), 0)                                     # and forward again
assert sc._peek is None and list(sc._root.children) == before[3]
for dx, dy in ((-dp(20), 0), (-dp(200), dp(180))):        # too short / a scroll
    sc._swipe(dx, dy)
    assert sc._peek is None

# a real touch drag across the lesson text does the same
from kivy.base import EventLoop
from kivy.clock import Clock
from kivy.input.motionevent import MotionEvent

class Finger(MotionEvent):
    def __init__(self, x, y):
        super().__init__("test", 1, self._s(x, y), is_touch=True, type_id="touch")
    @staticmethod
    def _s(x, y):
        return (x / (Window.width - 1.0), y / (Window.height - 1.0))
    def depack(self, args):
        self.sx, self.sy = args
        self.profile = ["pos"]
        super().depack(args)

def idle(n=30):
    for _ in range(n):
        EventLoop.idle()

EventLoop.ensure_window(); idle()
x, y = sc._sv.center_x + 150, sc._sv.center_y
f = Finger(x, y); EventLoop.post_dispatch_input("begin", f)
for step in range(1, 9):
    f.move(Finger._s(x - step * 40, y)); EventLoop.post_dispatch_input("update", f)
EventLoop.post_dispatch_input("end", f); idle()
assert sc._peek == sc._les["pos"] - 1, sc._peek
if len(sys.argv) > 1:
    sc.export_to_png(sys.argv[1])
press("Back to where I was"); idle()
assert sc._peek is None

while sc._les["pos"] < len(sc._les["steps"]):
    sc._next_step()
assert "Lesson complete!" in texts()
sc._swipe(-dp(200), 0)
assert sc._peek is None and "Lesson complete!" in texts()  # no swiping on the result page
press("Recap this lesson")
assert "Recap" in texts() and "Which number is even?" in texts() and "8" in texts()
press("Back")
assert "Lesson complete!" in texts()
press("Recap this lesson")
press("Quiz me on these again")
assert sc._les["kind"] == "practice" and len(sc._les["steps"]) == 3 and sc._stash is None
print("learn look back OK")
