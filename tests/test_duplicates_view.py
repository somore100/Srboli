# xvfb-run -a python3 tests/test_duplicates_view.py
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
from core import duplicates_core as dups                      # noqa: E402
from screens.disk_space_screen import DiskSpaceScreen         # noqa: E402


def pump(cond, secs=8):
    end = time.time() + secs
    while not cond() and time.time() < end:
        Clock.tick()
        time.sleep(0.01)
    return cond()


root = tempfile.mkdtemp()
for name in ("one.txt", "one (1).txt"):
    with open(os.path.join(root, name), "w") as f:
        f.write("same words")
dups._trash = lambda path: False            # tests never fill the real trash
dups.remove.__defaults__ = (dups._trash,)

s = DiskSpaceScreen()
view = s.dups
s.path_in.text = root
s.show_tab("dups")
assert s.holder.children == [view] and view.trash_btn.disabled
view.toggle_search()
assert pump(lambda: view.result is not None), s.status.text
assert "1 set of identical files" in s.status.text, s.status.text
texts = [w.text for w in view.list_box.children][::-1]
assert texts == ["2 copies, 10 bytes each", "[  ]  one.txt", "[  ]  one (1).txt"], texts
view.tick_spares()
assert view.ticked == {os.path.join(root, "one (1).txt")} and "Trash 1" in view.trash_btn.text
popup = view.ask_remove()
assert popup is not None and os.path.exists(os.path.join(root, "one (1).txt"))
popup.dismiss()
view.remove()
assert pump(lambda: not view._busy and "Removed 1" in s.status.text), s.status.text
assert os.listdir(root).count("one.txt") == 1 and "one (1).txt" not in os.listdir(root)
assert os.path.exists(os.path.join(root, dups.SET_ASIDE, "one (1).txt"))
assert view.result.groups == [] and view.trash_btn.disabled
# the list can be copied, and the two choices reach the search
assert s.copy_row.height > 0
with open(os.path.join(root, "one (1).txt"), "w") as f:
    f.write("same words")
os.mkdir(os.path.join(root, "list"))
with open(os.path.join(root, "list", "one.txt"), "w") as f:
    f.write("same words")
view.where.text = "Same folder only"
assert "again" in s.status.text, s.status.text
view.toggle_search()
assert pump(lambda: view.result is not None and not view._busy), s.status.text
assert [len(paths) for _size, paths in view.result.groups] == [2], view.result.groups
copied = []
from screens import disk_space_screen                         # noqa: E402
disk_space_screen.Clipboard.copy = copied.append
s.copy()
assert "one (1).txt" in copied[0] and "list" not in copied[0].split("\n", 1)[1], copied
s.show_tab("folders")
assert s.holder.children != [view]
print("duplicates view: OK")
