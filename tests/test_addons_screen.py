# The Add-ons, Tests and helper widgets. needs a display: xvfb-run -a python3 tests/test_addons_screen.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
os.environ["HOME"] = tempfile.mkdtemp()       # an unchosen run folder is made under it
os.environ["SRBOLI_NO_DOWNLOADS"] = "1"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kivy.base import EventLoop
from kivy.clock import Clock
EventLoop.ensure_window()

from core import addons_core as A
from screens.addons_screen import AddonsScreen


def tick(until, seconds=20):
    end = time.time() + seconds
    while not until():
        assert time.time() < end, "timed out"
        Clock.tick()
        time.sleep(0.02)


HELP = "usage: t [-h] [-c CODE]\n\noptions:\n  -h, --help  show this help message and exit\n  -c CODE  run this\n"
made = A.plan("py", which=lambda n: sys.executable)
addon = A.install(made, ask=lambda argv, cwd: HELP)
screen = AddonsScreen(name="addons")
screen.open(addon["id"])
assert list(screen.inputs) == ["-c"]
screen.inputs["-c"].text = "print('name?'); print('hello ' + input())"
assert "-c" in screen.shown.text
screen.run()
assert screen.running
tick(lambda: "name?" in screen.output.text)
screen.answer.text = "there"
screen._send(screen.answer)
tick(lambda: screen.running is None)
assert "hello there" in screen.output.text and "code 0" in screen.output.text, screen.output.text
assert A.load(addon["id"])["versions"][0]["works"]

screen.toggle_arrange()
screen.arrange("-c", label="Code")
screen.arrange("-c", hidden=True)
screen.toggle_arrange()
assert screen.inputs == {}
screen.toggle_arrange()
screen.arrange("-c", hidden=False)
screen.toggle_arrange()
assert list(screen.inputs) == ["-c"]
screen.show_help()
screen.versions().dismiss()
screen.ask_remove().dismiss()
screen.show_list()
screen.confirm(made).dismiss()
screen.source.text = "nothing like this"
screen.add()
tick(lambda: "not a GitHub link" in screen.note.text)

from screens.helpers_block import HelpersBlock
block = HelpersBlock(True, lambda v: None)
assert set(block.rows) == {"ffmpeg", "yt-dlp"}
block.auto.active = False

from screens.tests_screen import TestsScreen
tests = TestsScreen(name="tests")
assert tests.run_tools("morse")
tick(lambda: not tests.worker.is_alive() and "FUNCTEST" in tests.output.text, 200)
assert "morse" in tests.report and "1 passed" in tests.report, tests.report
assert tests.buttons["morse"].text.endswith("pass")
assert tests.run_speed()
tick(lambda: "start-up" in tests.output.text.lower() or "could not" in tests.output.text, 300)
assert "Slowest" in tests.output.text, tests.output.text
assert tests.run_layout()
tick(lambda: "layout" in tests.output.text.lower() and not tests.worker.is_alive(), 300)
assert "screens looked at" in tests.output.text, tests.output.text
# as on a phone: inside the running app, on throw-away data
import app_data
from kivy.core.window import Window
real = app_data.get_data_dir()
before = len(Window.children)
tests.in_app = True
assert tests.run_layout() and not tests.run_speed()           # one at a time
assert app_data.get_data_dir() != real
tick(lambda: not tests.walk.running, 400)
assert app_data.get_data_dir() == real and len(Window.children) == before
from screens.registry import SCREENS, not_here
here = sum(1 for r, _m, _c in SCREENS if not not_here(r))      # a tool this device cannot run is left out
assert f"{here} screens looked at" in tests.report and "did not build" not in tests.report, tests.report
assert tests.run_speed()
tests.walk.stop()
tick(lambda: not tests.walk.running, 100)
assert tests.report.startswith("Stopped after") and len(Window.children) == before
print("addons screen OK")
