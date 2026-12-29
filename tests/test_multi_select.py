# Picking several files: ranges and one by one, in File Explorer and in file pickers.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import explorer_core as core                   # noqa: E402

order = list("abcdef")
assert core.span(order, "b", "e") == list("bcde") and core.span(order, "e", "b") == list("bcde")
assert core.span(order, None, "c") == ["c"] and core.span(order, "b", "zz") == []
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("multi select: OK (screen part needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.base import EventLoop                          # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from core import pathbar                                 # noqa: E402
from screens.file_explorer_screen import FileExplorerScreen  # noqa: E402

pathbar.install()
from kivy.uix import filechooser                         # noqa: E402

d, out = tempfile.mkdtemp(), tempfile.mkdtemp()
names = ["f%d.txt" % i for i in range(6)]
for n in names:
    with open(os.path.join(d, n), "w") as f:
        f.write(n)
paths = [os.path.join(d, n) for n in names]


def keys(*mods):
    Window._modifiers = list(mods)
    Window.__class__.modifiers = property(lambda self: self._modifiers)


keys()
sc = FileExplorerScreen(name="explorer")
Window.add_widget(sc)
sc.go(d)
opened = []
sc.open_in_srboli = opened.append
sc.press(paths[1], False)                                # a plain click opens
assert opened == [paths[1]] and not sc.selected and sc.pick_bar.parent is None
keys("shift")
sc.press(paths[4], False)                                # from the last click to here
assert sc.selected == paths[1:5] and sc.pick_label.text == "4 picked" and sc.pick_bar.parent
keys("ctrl")
sc.press(paths[2], False)                                # one out, one in
sc.press(paths[0], False)
assert sorted(sc.selected) == [paths[0], paths[1], paths[3], paths[4]]
keys()
sc.press(paths[0], False)                                # while picking, a tap unpicks
assert paths[0] not in sc.selected and opened == [paths[1]]
assert sc.send_out() == {"files": sc.selected}
assert sc._key(Window, 27, 0, "", []) and not sc.selected and sc.pick_bar.parent is None
sc.long_press(paths[5])                                  # touch screens
sc.long_press(paths[3])
assert sorted(sc.selected) == paths[3:6]
sc.search.text = "f4"                                    # out of view: no longer picked
assert sc.selected == [paths[4]]
sc.search.text = ""
assert sc._key(Window, 97, 0, "a", ["ctrl"]) and len(sc.selected) == 6
sc.clear_selection()
sc.toggle(paths[0])
sc.toggle(paths[1])
sc.hold_selected(False)
assert sc.clip == (paths[:2], False)
sc.go(out)
sc.paste()
for _ in range(100):
    EventLoop.idle()
    if len(os.listdir(out)) == 2 and not sc._busy:
        break
assert sorted(os.listdir(out)) == names[:2] and len(os.listdir(d)) == 6
core.video_player_core.trash = lambda p, *a: (os.remove(p), "the trash")[1]
sc.select_all()
sc.delete_many(list(sc.selected))
assert os.listdir(out) == [] and "Moved 2" in sc.status.text

for p_ in paths:
    with open(p_, "w") as f:
        f.write("x")
sc.go(d)
sc.toggle(paths[0])
sc.toggle(paths[1])
pop = sc.rename_selected()
row = pop.panel.rules_box.children[0]
row.a.text, row.b.text = "f", "trip"
pop.panel.refresh()
assert [x["new"] for x in pop.panel.plan] == ["trip0.txt", "trip1.txt"]   # only the picked
pop.panel.do_rename()
assert sorted(os.listdir(d)) == ["f2.txt", "f3.txt", "f4.txt", "f5.txt", "trip0.txt", "trip1.txt"]
assert [x["old"] for x in pop.panel.plan] == ["trip0.txt", "trip1.txt"]
pop.panel.undo()
assert sorted(os.listdir(d)) == names and [x["old"] for x in pop.panel.plan] == names[:2]
pop.dismiss()
assert not sc.selected


class Touch:
    profile = ["button"]
    button = "left"
    is_double_tap = False

    def __init__(self):
        self.pos = (0, 0)


class Entry:
    def __init__(self, path):
        self.path, self.locked = path, False


for cls in (filechooser.FileChooserListView, filechooser.FileChooserIconView):
    chooser = cls(path=d, multiselect=True)
    Window.add_widget(chooser)
    for _ in range(60):
        EventLoop.idle()
        if len([p for p in chooser.files if p.endswith(".txt")]) == 6:
            break
    keys()
    chooser.entry_touched(Entry(paths[1]), Touch())
    keys("shift")
    chooser.entry_touched(Entry(paths[4]), Touch())
    assert sorted(chooser.selection) == paths[1:5], (cls.__name__, chooser.selection)
    keys()
    chooser.entry_touched(Entry(paths[2]), Touch())      # a plain click still unpicks one
    assert sorted(chooser.selection) == [paths[1], paths[3], paths[4]]
    Window.remove_widget(chooser)
print("multi select: OK")
