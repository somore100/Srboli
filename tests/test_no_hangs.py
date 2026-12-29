# tests/test_no_hangs.py - a job that never answers must not freeze the screen:
# Cancel works at once, the wait is shown, and late answers are ignored.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, threading, time
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if not os.environ.get("DISPLAY"):
    print("no hangs: skipped (needs a display)"); sys.exit(0)
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.clock import Clock
from core import video_dl_core as core
from screens.video_dl_screen import VideoDlScreen

core.backend = lambda: ("module", "test")
release, entered = threading.Event(), threading.Event()


def stuck(url, folder, label, on_progress=None, cancel=None, on_line=None, playlist=False):
    entered.set()
    release.wait(30)                    # like a lookup that ignores Cancel
    return "/tmp/late.mp4"


core.download = stuck
scr = VideoDlScreen()
scr.url_in.text = "https://example.com/v"
scr.start()
assert scr._busy and entered.wait(5)
scr._started -= 50                       # as if 50 s had passed
scr._tick(0)
assert "Cancel" in scr.status.text and "slow" in scr.status.text, scr.status.text
t = time.monotonic()
scr.cancel()
assert time.monotonic() - t < 1 and not scr._busy and scr.status.text == "Cancelled."
assert not scr.go_btn.disabled and scr.cancel_btn.disabled
release.set()                            # the stuck run finally "finishes"
scr.job_thread.join(5)
for _ in range(5):
    Clock.tick()
assert scr.status.text == "Cancelled." and not scr.last_file, scr.status.text
# a new run works straight after
core.download = lambda *a, **k: "/tmp/new.mp4"
scr.url_in.text = "https://example.com/w"
scr.start(); scr.job_thread.join(5)
for _ in range(5):
    Clock.tick()
assert not scr._busy and scr.last_file == "/tmp/new.mp4"
print("no hangs: OK")
