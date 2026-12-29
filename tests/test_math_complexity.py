# tests/test_math_complexity.py - Math Steps: measured complexity, the calculator and auto-calculate.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, random, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import math_steps_core as m

# a score from structure, not a picked label
score = lambda t: m.complexity_score(t)[0]
assert score("x+1=3") == 1 < score("3(x+2)=15") < score("3(2x-1)-2(x+4)=5(x-2)+x-7")
assert score("x^2-4=0") == 3 and "quadratic" in m.complexity_score("x^2-4=0")[1]
assert m.complexity_score("x+") == (None, [])
# every level 1..10 can be generated, is solvable, and measures what was asked
for want in m.COMPLEXITY_LEVELS:
    for seed in range(6):
        t = m.generate(want, random.Random(seed * 31 + want))
        assert abs(score(t) - want) <= 1, (want, t, score(t))
        steps = m.solution(t)
        assert steps, t
        s = m.Session(t)
        for line, _why in steps:
            assert s.submit(line).kind == "ok", (t, line)
        assert s.status(), t
for name in ("Easy", "Medium", "Hard", "Complexity 9"):
    assert m.generate(name, random.Random(1))

# ':' is division
assert m.calc("12:4") == "3"
assert m.calc("2+3*4") == "14" and m.calc("7/2") == "7/2  (= 3.5)"
assert m.calc("sqrt(16)") == "4" and m.calc("1^2*sqrt(600*359):2").startswith("about 232.0")
for bad in ("2x+1", "1/0", "3+"):
    try:
        m.calc(bad)
        raise SystemExit("calc accepted " + bad)
    except m.MathError:
        pass

# auto-calculate only folds number parts and keeps the meaning
assert m.fold_numbers("2*3 + x = 10") == "6 + x = 10"
assert m.fold_numbers("12:4+x=7") == "3 + x = 7"
assert m.fold_numbers("(1+2)x - 4 = 8") == "3x - 4 = 8"
assert m.fold_numbers("x+1 = 3") is None
for t in ("2*3 + x = 10", "-3*2x + 2^3 = 1", "x - (2 - 5) = 4*2", "x/(1+1) = 3 - 1/2", "5 - (x - 2*2) = 9"):
    new = m.fold_numbers(t)
    if new:
        a, b = m.parse_line(t), m.parse_line(new)
        assert a.P == b.P, (t, new)

# counters reach the summary
s = m.Session("2x + 3 = 11")
assert "calculator" not in s.summary()
s.calc_uses, s.auto_uses = 3, 1
assert "Used the calculator for 3 calculations." in s.summary() and "auto-calculate 1 time." in s.summary()

# screen
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from screens.math_steps_screen import MathStepsScreen
sc = MathStepsScreen(name="m")
Window.add_widget(sc)
for _ in range(4): Clock.tick()
assert sc.level.text == "Complexity 3" and len(sc.level.values) == 10
sc.level.text = "Complexity 7"
sc.practice()
for _ in range(4): Clock.tick()
assert sc.session.score in (6, 7, 8) and f"complexity {sc.session.score}/10" in sc.info.text, sc.info.text
sc.problem_in.text = "2x + 3 = 11"; sc.start()
sc.side_work(True)
sc.side_notes.text = "11 - 3"
sc.calculate_line()
assert sc.side_notes.text.endswith("\n= 8") and sc.session.calc_uses == 1, sc.side_notes.text
sc.step_in.text = "2x = 11 - 3"
sc.auto_calc()
assert sc.step_in.text == "2x = 8" and sc.session.auto_uses == 1, sc.step_in.text
sc.auto_calc()                                     # nothing left to calculate: not counted
assert sc.session.auto_uses == 1
sc.check()
sc.step_in.text = "x = 4"; sc.check()
assert "Used the calculator for 1 calculation." in sc.feedback.text and "auto-calculate 1 time" in sc.feedback.text, sc.feedback.text
assert sc.auto_btn.disabled
print("math complexity OK")
