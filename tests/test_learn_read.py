# tests/test_learn_read.py - "Read" in lessons; a stand-in voice, no sound.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import sys
import tempfile
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app_data
app_data._APP_DIR = tempfile.mkdtemp()

from core import demo_course
from core import learn_core as L
from core import voice_prefs
from kivy.clock import Clock
from screens import learn_screen as ls

assert ls.spoken(["- One **two**\n- [b]three[/b]!", "", "a &bl;1&br; `x`"]) == "One two. three! a [1] x."


class Voice:
    def __init__(self):
        self.said, self.gate = [], threading.Event()

    def say(self, text, rate, cancelled):
        self.gate.wait(5)
        self.said.append(text)

    def stop(self):
        self.gate.set()


voice = Voice()
voice_prefs.factory = lambda data_dir, name: (lambda: voice)


def buttons(scr):
    return [w for w in scr.walk() if getattr(w, "text", "") in ("Read", "Stop")]


scr = ls.LearnScreen()
plan, _ = L.parse_plan(json.dumps(demo_course.COURSE))
L.save_plan(plan)
scr._plan = plan
scr._start_lesson(0, 0)
Clock.tick()
b, = buttons(scr)
b.dispatch("on_release")
assert b.text == "Stop"
voice.gate.set()
scr._reader.thread.join(5)
Clock.tick()
assert b.text == "Read" and "choice" in voice.said[0], voice.said

# moving on cuts the voice off and the new page has its own button
voice.gate.clear()
b.dispatch("on_release")
scr._next_step()
assert voice.gate.is_set() and b.text == "Read" and buttons(scr)[0] is not b

for page in (lambda: scr._look_back(0), lambda: scr._show_recap(0, 0)):
    page()
    Clock.tick()
    assert len(buttons(scr)) == 1
    buttons(scr)[0].dispatch("on_release")
    scr._reader.thread.join(5)
assert "Answer:" in voice.said[-1]
scr.on_leave()
print("learn read: OK")
