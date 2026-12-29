# tests/test_pomodoro_screen.py - xvfb-run -a python3 tests/test_pomodoro_screen.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screens.pomodoro_screen import PomodoroScreen
from core import pomodoro_core as core
core.save = lambda *a, **k: None            # never touch the real saved settings
from core import notify
sent = []
notify.send_notification = lambda *a, **k: sent.append(a)    # no real desktop popups

sc = PomodoroScreen()
sc.days = {}
# the next phase does not start (and notify) by itself unless switched on
assert sc.timer.settings["auto"] is False and "off" in sc.auto_btn.text
sc.toggle_auto(); assert sc.timer.settings["auto"] is True
sc.spinners["work"].text = "Focus: 1 min"
assert sc.timer.settings["work"] == 1 and sc.time_label.text == "01:00"
sc.toggle(); assert sc.timer.running and sc.go_btn.text == "Pause" and sc._ev is not None
sc.timer._last -= 61                       # pretend 61 seconds went by
sc._tick(0)
assert sc.timer.phase == core.SHORT and sum(d["rounds"] for d in sc.days.values()) == 1
assert "1 focus rounds" in sc.info.text
sc.toggle(); assert not sc.timer.running and sc._ev is None
sc.toggle_auto(); assert sc.timer.settings["auto"] is False and "off" in sc.auto_btn.text
sc.reset(); assert sc.timer.phase == core.WORK and sc.time_label.text == "01:00"
assert len(sent) == 1
print("pomodoro screen OK")

# hiding the tool stops a running timer
from screens.pomodoro_screen import PomodoroScreen as _PS
_s = _PS(name="p"); _s.toggle()
assert _s.timer.running
_s.stop_background()
assert not _s.timer.running and _s._ev is None
print("stop_background ok")
