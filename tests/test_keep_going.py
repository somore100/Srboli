# tests/test_keep_going.py - closing the window while something is still going.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
os.environ.setdefault("KIVY_NO_ARGS", "1")

from core.keep_going import KeepGoing, jobs       # noqa: E402

screens = {"music": SimpleNamespace(playing=False, paused=False),
           "video_dl": SimpleNamespace(_busy=False, _paused=False, _asking=None)}
sm = SimpleNamespace(has_screen=screens.__contains__, get_screen=screens.__getitem__)
did = []
window = SimpleNamespace(bind=lambda **kw: None, hide=lambda: did.append("hide"),
                         show=lambda: did.append("show"))
app = SimpleNamespace(stop=lambda: did.append("stop"))
keep = KeepGoing(app, sm, window)

assert not jobs(sm) and not keep.on_close()             # nothing going: it just closes
screens["music"].playing = True
screens["music"].paused = True
assert not keep.on_close()
screens["music"].paused = False
assert not keep.on_close(source="keyboard")
assert keep.on_close() and keep.popup                   # the window stays, with a question
assert not keep.on_close()                              # closing again means it
keep.popup.keep.dispatch("on_release")
assert did == ["hide"] and keep.hidden
keep.check()
assert did == ["hide"]                                  # still playing
keep.show()
assert did == ["hide", "show"] and not keep.hidden

screens["music"].playing = False
screens["video_dl"]._busy = True
assert jobs(sm) == ["A video is downloading"]
keep.hide()
screens["video_dl"]._asking = object()                  # a question brings the window back
keep.check()
assert did[-1] == "show"
screens["video_dl"]._asking = None
keep.hide()
screens["video_dl"]._busy = False
keep.check()
assert did[-1] == "stop"
keep.show()
print("keep going OK")
