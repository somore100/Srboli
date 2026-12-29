# A big text file says "Opening..." before the box lays it out (which takes seconds);
# a small one opens at once. (kivy, a display)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop                               # noqa: E402
EventLoop.ensure_window()
from kivy.clock import Clock                                  # noqa: E402
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from screens import text_editor_screen as te                  # noqa: E402

folder = tempfile.mkdtemp()
small, big = os.path.join(folder, "small.txt"), os.path.join(folder, "big.txt")
with open(small, "w") as f:
    f.write("hello")
with open(big, "w") as f:
    f.write("line\n" * 60_000)

s = te.TextEditorScreen(name="text_editor")
s.open_path(small)
assert s._ed.text == "hello" and not s._dirty and s._file is None
s.open_path(big)
assert s._ed.text == "hello" and "one moment" in s._status.text
end = time.time() + 30
while s._ed.text == "hello" and time.time() < end:
    Clock.tick()
    time.sleep(0.01)
assert len(s._ed.text) == 300_000 and not s._dirty and "big.txt (opened" in s._status.text
s._load(small, small, "small.txt")
assert s._file == small and s._status.text == "small.txt"
print("big text file: OK")
