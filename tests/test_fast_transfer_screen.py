# Fast Copy, clicked through: rules, the second press for Move, the report.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("fast copy screen: skipped (needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from screens.fast_transfer_screen import FastTransferScreen  # noqa: E402


def put(path, data, age=3600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    t = time.time() - age
    os.utime(path, (t, t))


def wait(sc):
    end = time.time() + 30
    Clock.tick()
    while time.time() < end and sc._busy:
        Clock.tick()
        time.sleep(0.01)
    for _ in range(5):
        Clock.tick()
    assert not sc._busy, sc._status.text


base = tempfile.mkdtemp()
a, b = os.path.join(base, "from"), os.path.join(base, "to")
put(a + "/same.txt", b"one"); put(b + "/same.txt", b"one")
put(a + "/diff.txt", b"new"); put(b + "/diff.txt", b"old")
put(a + "/sub/fresh.txt", b"fresh"); os.makedirs(a + "/empty")

sc = FastTransferScreen(name="fast_transfer")
Window.add_widget(sc)
assert sc.rules() == ("skip", "both", False, False) and sc._concurrency_input.text == ""
sc.start()
assert "Choose" in sc._status.text
sc._source, sc._dest = a, os.path.join(a, "sub")
sc.start()
assert "inside" in sc._status.text and not sc._busy
sc._dest = b
sc._concurrency_input.text = "3"
sc.start()
wait(sc)
assert "2 copied and checked, 1 already there" in sc._status.text, sc._status.text
assert sc._concurrency_input.text == "3"                  # not overwritten by the advice
assert os.path.isdir(b + "/empty") and os.path.exists(b + "/diff (1).txt")
assert "3 at once" not in sc._summary.text and "At once: 3" in sc._summary.text

sc._diff_pick.text = "Replace"
sc._orig_pick.text = "Delete the original"
sc._mode_spinner.text = "Move"
assert "deleted" in sc._summary.text
sc.start()
wait(sc)
assert "Press Move again" in sc._status.text and os.path.exists(a + "/diff.txt")
sc.start()
wait(sc)
assert "moved and checked" in sc._status.text, sc._status.text
assert os.listdir(a) == [] and open(b + "/diff.txt", "rb").read() == b"new"

# the choices are remembered, the Move choice is not
again = FastTransferScreen(name="fast_transfer2")
assert again.rules() == ("skip", "replace", False, True) and again._mode_spinner.text == "Copy"
assert again._concurrency_input.text == "3"
print("fast copy screen: OK")
