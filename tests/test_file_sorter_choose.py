# tests/test_file_sorter_choose.py - xvfb-run -a python3 tests/test_file_sorter_choose.py  (kivy screens.)
# The folder condition, .txt sidecars, and choosing files between Preview and Apply.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import file_sorter_core as fs
from core import file_sorter_watch as fsw

tmp = tempfile.mkdtemp()
src, gal = os.path.join(tmp, "wait list"), os.path.join(tmp, "gallery")

def make(rel, data=None):
    p = os.path.join(src, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(data or rel)
    return p

def files(folder):
    return sorted(os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/")
                  for d, _, names in os.walk(folder) for n in names)

def rule(op, dest):
    return {"name": dest, "enabled": True, "logic": "AND",
            "conditions": [{"field": "folder", "op": op, "value": "Duo"}],
            "action": {"type": "move", "dest": os.path.join(gal, dest),
                       "keep_path": True, "sidecars": True}}

rules = [rule("is_inside", "Duos"), rule("is_not_inside", "Characters")]

def fill():
    return [make("duo/A+B/v1/x.png"), make("duo/A+B/v1/x.txt"), make("Jess/v2/y.png"),
            make("Jess/v2/y.png.txt"), make("Jess/v2/z.png"), make("Jess/notes.txt")]

paths = fill()
plan = fs.build_plan(paths, rules, src)
assert len(plan) == 4, plan                     # the two sidecars travel with their pictures
assert fs.build_plan(paths, rules) == []        # no source folder: folder rules match nothing
assert fs.condition_problem([r["conditions"][0] for r in (rules[0], rules[1])], "AND")
os.makedirs(os.path.join(gal, "Characters", "Jess", "v2"))
open(os.path.join(gal, "Characters", "Jess", "v2", "y.png.txt"), "w").write("older")
for path, matched in plan:
    fs.apply_action(path, matched[0]["action"], 1, lambda m: None,
                    root=fs.keep_root(matched[0], path, src))
assert files(src) == [], files(src)
# "duo" itself is not repeated under Duos; a taken .txt name keeps pairs together
assert files(gal) == ["Characters/Jess/notes.txt", "Characters/Jess/v2/y (1).png",
                      "Characters/Jess/v2/y (1).png.txt", "Characters/Jess/v2/y.png.txt",
                      "Characters/Jess/v2/z.png", "Duos/A+B/v1/x.png", "Duos/A+B/v1/x.txt"], files(gal)

# copy: a second run copies nothing twice
gal2 = os.path.join(tmp, "gallery2")
a = make("c/a.png"); make("c/a.txt")
action = {"type": "copy", "dest": gal2, "sidecars": True}
fs.apply_action(a, action, 1, lambda m: None)
fs.apply_action(a, action, 1, lambda m: None)
assert files(gal2) == ["a.png", "a.txt"], files(gal2)

# the background watcher does the same, and leaves a pair whose .txt is still empty
import shutil, time
shutil.rmtree(src); shutil.rmtree(gal)
paths = fill()
make("duo/A+B/v1/x.txt"); open(os.path.join(src, "duo", "A+B", "v1", "x.txt"), "w").close()
for p in paths:
    os.utime(p, (time.time() - 60,) * 2)
fs.save_ruleset(fs.LAST_USED_KEY, rules)
fsw.save_config({"enabled": True, "source_folder": src, "recursive": True,
                 "ruleset": fs.LAST_USED_KEY, "settle_seconds": 5})
fsw.scan_once()
assert files(src) == ["duo/A+B/v1/x.png", "duo/A+B/v1/x.txt"], files(src)
assert "Characters/Jess/v2/y.png.txt" in files(gal)

# the screen: preview, untick a folder, apply
shutil.rmtree(src); shutil.rmtree(gal)
fill()
from kivy.config import Config
Config.set("graphics", "width", "420"); Config.set("graphics", "height", "420")
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.clock import Clock
from screens.file_sorter_screen import FileSorterScreen, RuleEditorPopup

ed = RuleEditorPopup(on_save=lambda r: None, existing=rules[0], existing_groups=[])
assert ed._draft()["action"]["sidecars"] is True
assert ed._draft()["conditions"] == rules[0]["conditions"]

def wait(cond):
    end = time.time() + 30
    while not cond():
        assert time.time() < end, "timed out"
        Clock.tick(); time.sleep(0.02)

sc = FileSorterScreen(name="s"); Window.add_widget(sc)
for _ in range(20):
    Clock.tick(); time.sleep(0.02)             # let the saved rules load first
sc._rules, sc._source_folder = rules, src
sc._settle_in.text = "0"
for p in fs.tree_files(fs.folder_tree([os.path.join(d, n) for d, _, ns in os.walk(src) for n in ns], src)):
    os.utime(p, (time.time() - 60,) * 2)
sc._run_preview()
wait(lambda: not sc._busy)
assert len(sc._plan) == 4 and not sc._pick_btn.disabled
pop = sc._choose_files()
assert "4 of 4" in pop.parts["count"].text and pop.parts["apply"].text == "Apply to 4"

# the wheel scrolls the same way as everywhere in Kivy ("scrollup" = wheel down)
from kivy.input.motionevent import MotionEvent
class Wheel(MotionEvent):
    def depack(self, args):
        self.is_touch, self.profile = True, ["pos", "button"]
        self.sx, self.sy = args
        super().depack(args)
for k in (("Jess",), ("Jess", "v2"), ("duo",), ("duo", "A+B"), ("duo", "A+B", "v1")):
    pop.parts["toggle"](k)
for _ in range(20):
    Clock.tick(); time.sleep(0.02)
sv = pop.parts["scroll"]
assert pop.parts["box"].height > sv.height and sv.scroll_y == 1, (pop.parts["box"].height, sv.height)
x, y = sv.to_window(*sv.center, False)
wheel = Wheel("test", 1, [x / Window.width, y / Window.height])
wheel.scale_for_screen(Window.width, Window.height)
wheel.pos = sv.center
wheel.button = "scrollup"
sv.on_touch_down(wheel)
for _ in range(10):
    Clock.tick(); time.sleep(0.02)
assert sv.scroll_y < 1, ("wheel down must move the list down", sv.scroll_y)
pop.parts["set"]([os.path.join(src, "Jess", "v2", n) for n in ("y.png", "z.png")], False)
assert "2 of 4" in pop.parts["count"].text
pop.parts["done"].dispatch("on_release")
assert "2 of 4" in sc._status.text and not sc._apply_btn.disabled
sc._run_apply()
wait(lambda: not sc._busy)
assert sc._status.text.startswith("2 done."), sc._status.text
assert sc._results.parts["box"].children
sc._results.dismiss()
assert files(src) == ["Jess/v2/y.png", "Jess/v2/y.png.txt", "Jess/v2/z.png"], files(src)
assert files(gal) == ["Characters/Jess/notes.txt", "Duos/A+B/v1/x.png", "Duos/A+B/v1/x.txt"], files(gal)
print("file sorter choose OK")

# a .txt kept in a text folder beside the pictures travels too, into the same folder
base = tempfile.mkdtemp()
src2, dst2 = os.path.join(base, "in"), os.path.join(base, "out")
os.makedirs(os.path.join(src2, "gen 01", "text output files"))
pic, note = os.path.join(src2, "gen 01", "p.png"), os.path.join(src2, "gen 01", "text output files", "p.txt")
open(pic, "w").write("p"); open(note, "w").write("t")
move = {"type": "move", "dest": dst2, "keep_path": True, "sidecars": True}
r = {"name": "n", "conditions": [{"field": "name", "op": "contains", "value": "p"}], "action": move}
assert [p for p, _ in fs.build_plan([pic, note], [r], src2)] == [pic]
fs.apply_action(pic, move, 1, lambda m: None, root=src2)
assert files(dst2) == ["gen 01/p.png", "gen 01/text output files/p.txt"], files(dst2)
print("file sorter text folders OK")
