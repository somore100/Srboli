# tests/test_explorer.py - File Explorer: listing, file actions, the screen, and
# files passed on the command line.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import explorer_core as core
from core import launch_target as lt

d = tempfile.mkdtemp()
os.mkdir(os.path.join(d, "Zeta"))
for n in ("b.txt", "A.txt", ".secret"):
    open(os.path.join(d, n), "w").write("hello")
entries, total = core.listing(d)
assert [e[0] for e in entries] == ["Zeta", "A.txt", "b.txt"] and total == 3
assert core.listing(d, hidden=True)[1] == 4 and core.listing(d, "a.t")[1] == 1
assert core.listing(d, limit=1)[1] == 3
assert core.human(5) == "5 B" and core.human(2048) == "2.0 KB"
sub = core.new_folder(d, "new")
for bad in ("", "..", "a/b", "new"):
    try:
        core.new_folder(d, bad); raise SystemExit("accepted " + repr(bad))
    except ValueError:
        pass
a = os.path.join(d, "A.txt")
copy = core.paste(a, d)
assert copy.endswith("A (2).txt") and os.path.isfile(a)          # never overwrites
moved = core.paste(copy, sub, move=True)
assert os.path.isfile(moved) and not os.path.exists(copy)
assert core.paste(a, d, move=True) == a
try:
    core.paste(d, sub); raise SystemExit("folder copied into itself")
except ValueError:
    pass
try:
    core.rename(a, "b.txt"); raise SystemExit("renamed over a file")
except ValueError:
    pass

f = os.path.join(d, "b.txt")
assert lt.extract_files(["srboli", f]) == ([f], ["srboli"])
assert lt.extract_files(["srboli", "--cli", f]) == ([], ["srboli", "--cli", f])
assert lt.extract_files(["srboli", "nope"]) == ([], ["srboli", "nope"])

from kivy.core.window import Window
from kivy.uix.button import Button
from core import folder_icons_core as icons
from screens.file_explorer_screen import FileExplorerScreen
png = icons.color_icon("#e5484d")
open(os.path.join(d, "Zeta", ".directory"), "w").write(f"[Desktop Entry]\nIcon={png}\n")
assert icons.current_icon(os.path.join(d, "Zeta")) == png and icons.current_icon(sub) is None
sc = FileExplorerScreen(name="explorer"); Window.add_widget(sc)
sc.go(d)
names = [w.text for w in sc.walk() if isinstance(w, Button)]
assert "Zeta" in names and any(t.startswith("A.txt") for t in names)
assert any(getattr(w, "source", "") == png for w in sc.walk())
sc.tap(os.path.join(d, "Zeta"), True); assert sc.folder.endswith("Zeta")
sc.up(); assert sc.folder == d
sc.hold(f, move=False); assert not sc.paste_btn.disabled
core.video_player_core.trash = lambda p, *a: (os.remove(p), "the trash")[1]
sc.delete(f); assert not os.path.exists(f) and "trash" in sc.status.text
sc.actions(a, False)
from kivy.base import EventLoop

# a folder of hundreds: the first rows at once, the rest over the next frames
big = tempfile.mkdtemp()
for i in range(120):
    open(os.path.join(big, f"f{i:03}.txt"), "w").close()
sc.go(big)
assert len(sc.rows.children) == 24 and len(sc._order) == 120
sc.select_all()
for _ in range(40):
    EventLoop.idle()
assert len(sc.rows.children) == 120 and sc._fill is None
assert all(b.background_color == sc._rows[sc._order[0]].background_color for b in sc._rows.values())
sc.clear_selection()
sc.go(d)                                            # leaving while it fills is fine
assert sc.rows.ready_at > 0


class Tap:
    pos, is_mouse_scrolling = sc.rows.center, False


assert sc.rows.on_touch_down(Tap()) is True         # a tap meant for the old list
assert not sc.selected and sc.folder == d

# several picked files open together
from kivy.app import App
sent = []
real_app = App.get_running_app
App.get_running_app = staticmethod(lambda: type("A", (), {"_open_external": lambda s, i: sent.append(i)})())
picked = [os.path.join(d, n) for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))][:3]
sc.selected = list(picked)
sc.open_selected()
assert sent and sent[0]["path"] == picked[0] and sent[0]["more"] == picked[1:], sent
sc.selected = [d]
sc.open_selected()
assert len(sent) == 1 and "files" in sc.status.text
App.get_running_app = real_app
sc.clear_selection()

# a long press does not fire on a stalled frame before the lift has been read
from screens.file_explorer_screen import _Row
held = []
row = _Row(lambda: None, lambda: held.append(1))
row._long(1.5)
assert not held and row._timer is not None
row._stop()                                         # the queued lift arrives
for _ in range(10):
    EventLoop.idle()
assert not held
if len(sys.argv) > 1:
    Window.children[0].dismiss(animation=False)
    Window.size = (420, 700)
    for _ in range(20): EventLoop.idle()
    Window.screenshot(name=sys.argv[1])
print("explorer OK")
