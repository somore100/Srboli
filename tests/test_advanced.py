# The simple screens: the main path is in view, the rest opens under "Advanced", and
# Fast Copy's one button does the whole job.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("advanced: skipped (needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                             # noqa: E402
from core.advanced import Advanced                       # noqa: E402
from screens.fast_transfer_screen import FastTransferScreen   # noqa: E402

fold = Advanced()
assert not fold.is_open and fold.button.text.endswith("+")
fold.button.dispatch("on_release")
assert fold.is_open and fold.button.text.endswith("-")
fold.show(False)
assert not fold.is_open


def wait(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        Clock.tick()
        if cond():
            return True
        time.sleep(0.01)
    return False


tmp = tempfile.mkdtemp()
src, dst = os.path.join(tmp, "src"), os.path.join(tmp, "dst")
os.makedirs(src)
os.makedirs(dst)
with open(os.path.join(src, "a.txt"), "w") as f:
    f.write("hello")
os.utime(os.path.join(src, "a.txt"), (time.time() - 60,) * 2)

sc = FastTransferScreen(name="fast_transfer")
sc.start()
assert "first" in sc._status.text and not sc._go
sc._source, sc._dest = src, dst
sc.start()                                               # one press: look, then copy
assert wait(lambda: not sc._busy and "Done" in sc._status.text), sc._status.text
found = [n for _r, _d, names in os.walk(dst) for n in names]
assert "a.txt" in found and os.path.exists(os.path.join(src, "a.txt"))

sc._mode_spinner.text = "Move"                           # moving asks for a second press
assert sc._start_btn.text == "Move"
sc._orig_pick.text = "Delete the original"              # a.txt is already there, identical
sc.start()
assert wait(lambda: not sc._busy and "Press Move again" in sc._status.text), sc._status.text
assert os.path.exists(os.path.join(src, "a.txt"))
sc.start()
assert wait(lambda: not sc._busy and "Done" in sc._status.text), sc._status.text
assert not os.path.exists(os.path.join(src, "a.txt"))
print("advanced: OK")
