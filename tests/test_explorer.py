# tests/test_explorer.py - File Explorer: listing, file actions, the screen, and
# files passed on the command line.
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
if len(sys.argv) > 1:
    from kivy.base import EventLoop
    Window.children[0].dismiss(animation=False)
    Window.size = (420, 700)
    for _ in range(20): EventLoop.idle()
    Window.screenshot(name=sys.argv[1])
print("explorer OK")
