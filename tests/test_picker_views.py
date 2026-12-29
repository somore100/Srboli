# tests/test_picker_views.py - xvfb-run -a python3 tests/test_picker_views.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
import core.pathbar as pb
pb.install()
import kivy.uix.filechooser as fc

def tick(n=4):
    for _ in range(n): EventLoop.idle()

def wait(cond, secs=10):
    end = time.time() + secs
    while time.time() < end:
        tick(2)
        if cond(): return True
        time.sleep(0.02)
    return False

d = tempfile.mkdtemp()
from PIL import Image
Image.new("RGB", (300, 150), "red").save(os.path.join(d, "pic.png"))
def put(name, size, mtime):
    p = os.path.join(d, name)
    with open(p, "wb") as f: f.write(b"x" * size)
    os.utime(p, (mtime, mtime))
put("bbb.txt", 10, 1000); put("aaa.mp4", 3000, 3000); put("ccc.zip", 500, 2000)
os.mkdir(os.path.join(d, "folder"))

def ready(ch, view="virtual"):
    lay = ch.layout
    if getattr(lay, "VIEWNAME", "") != view:
        return False
    if view == "list":                                   # Kivy's tree: entries made, loading over
        return bool(ch._items) and getattr(ch, "_gitems", None) is None
    return not lay._msg.text.startswith("Reading")

def names(ch):
    return [os.path.basename(r["path"]) for r in ch.layout.data if r["name"] != "../"]

def make(cls):
    box = BoxLayout(orientation="vertical", size=Window.size)
    ch = cls(path=d)
    box.add_widget(ch)
    Window.add_widget(box)
    assert wait(lambda: ready(ch, "virtual" if cls is fc.FileChooserIconView else "list")), "loading never finished"
    return box, ch

# ---- picture view: tiles, sorted by name with folders first
box, ch = make(fc.FileChooserIconView)
assert ch.layout.VIEWNAME == "virtual" and ch.layout.tiles
assert names(ch) == ["folder", "aaa.mp4", "bbb.txt", "ccc.zip", "pic.png"], names(ch)
assert any(isinstance(w, pb.PathBar) for w in box.children) and any(isinstance(w, pb.PreviewBar) for w in box.children)
bar = next(w for w in box.children if isinstance(w, pb.PathBar))
assert "Icons" in bar._view_btn.text and "Name" in bar._sort_btn.text

# the picture gets a real thumbnail, other files keep their type icon
def tiles():
    return {os.path.basename(v.path): v for v in ch.layout.rv.layout_manager.children}
assert wait(lambda: "pic.png" in tiles())
icon_tex = pb._icon_texture("image")
assert wait(lambda: tiles()["pic.png"]._img.texture is not icon_tex), "no thumbnail arrived"
assert tiles()["bbb.txt"]._img.texture is pb._icon_texture("text")

# ---- sorting: folders stay first, then by the chosen order
def sorted_by(mode, want):
    pb.SORT[0] = mode; ch._trigger_update()
    assert wait(lambda: names(ch) == want), (mode, names(ch), want)

sizes = {n: os.path.getsize(os.path.join(d, n)) for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))}
sorted_by("date", ["folder", "pic.png", "aaa.mp4", "ccc.zip", "bbb.txt"])               # newest first
sorted_by("size", ["folder"] + sorted(sizes, key=lambda n: (-sizes[n], n)))             # largest first
sorted_by("type", ["folder", "aaa.mp4", "pic.png", "bbb.txt", "ccc.zip"])               # by extension
sorted_by("name", ["folder", "aaa.mp4", "bbb.txt", "ccc.zip", "pic.png"])

# ---- switching to the list: a small folder keeps Kivy's tree, and back again
ch.set_view("list"); assert wait(lambda: ready(ch, "list")), ch.layout
assert ch.layout.VIEWNAME == "list" and "Icons" not in ch.view_text() and ch.view_text() == "List"
ch.set_view("icon"); assert wait(lambda: ready(ch)) and names(ch)[1] == "aaa.mp4"

# ---- search: this folder narrows the list as you type
ch.toggle_search(); assert ch._search.shown
ch._search._input.text = "aa"
assert wait(lambda: names(ch) == ["aaa.mp4"], 5), names(ch)
ch._search._input.text = "zzz"
assert wait(lambda: names(ch) == [] and ch.layout._msg.text == "No matching files.", 5), ch.layout._msg.text
ch._search.hide(); assert not ch._search.shown
assert wait(lambda: len(names(ch)) == 5), names(ch)

# Ctrl+F finds the picker on screen
pb._find_key(Window, 102, 0, "f", ["ctrl"]); assert ch._search.shown
pb._find_key(Window, 102, 0, "f", ["ctrl"]); assert not ch._search.shown

# ---- search everywhere finds files below the folder (runs on a thread, results arrive)
sub = os.path.join(d, "folder", "deep"); os.makedirs(sub); put("folder/deep/needle_file.txt", 5, 1)
ch._search._everywhere = True
ch._search._root = lambda: d
ch._search._search_everywhere("needle")
from kivy.core.window import Window as W
pops = [w for w in W.children if w.__class__.__name__ == "Popup"]
assert pops, "no results window"
buttons = []
def collect(w):
    for c in w.children:
        if c.__class__.__name__ == "Button" and "needle_file" in getattr(c, "text", ""): buttons.append(c)
        collect(c)
assert wait(lambda: (collect(pops[0]) or buttons), 8)
buttons[0].dispatch("on_release")
assert wait(lambda: ch.path == sub and ready(ch) and names(ch) == ["needle_file.txt"]), (ch.path, names(ch))
pops[0].dismiss()

# ---- the list-based pickers get the same bars
big = tempfile.mkdtemp()
for i in range(700):
    open(os.path.join(big, f"f{i:04d}.txt"), "w").close()
box2 = BoxLayout(orientation="vertical", size=Window.size)
lv = fc.FileChooserListView(path=big)
box2.add_widget(lv); Window.add_widget(box2)
assert wait(lambda: any(isinstance(w, pb.PathBar) for w in box2.children) and any(isinstance(w, pb.PreviewBar) for w in box2.children))
# a big folder in the list view: not Kivy's tree (it builds every line) but recycled rows
assert wait(lambda: ready(lv), 20) and len(names(lv)) == 700 and lv.view_text() == "List (big folder)", (lv.layout, len(names(lv)))
assert len(lv.layout.rv.layout_manager.children) < 60, len(lv.layout.rv.layout_manager.children)   # only what is on screen

# ---- a huge folder: it opens at once, builds few widgets, sorts and searches without freezing
huge = tempfile.mkdtemp()
for i in range(30000):
    open(os.path.join(huge, f"clip_{i:05d}.mp4"), "w").close()
box3 = BoxLayout(orientation="vertical", size=Window.size)
hv = fc.FileChooserIconView(path=huge)
box3.add_widget(hv); Window.add_widget(box3)
t0 = time.time(); worst = 0.0
def settled():
    global worst
    t = time.time(); EventLoop.idle(); worst = max(worst, time.time() - t)
    return ready(hv) and len(hv.layout.data) >= 15000
end = time.time() + 30
while time.time() < end and not settled(): pass
load = time.time() - t0
assert len(hv.layout.data) == pb.MAX_ROWS + 1, len(hv.layout.data)               # the "up" tile and the first 15000
assert hv.layout._msg.text.startswith("Showing the first 15000 of 30000"), hv.layout._msg.text
assert len(hv.layout.rv.layout_manager.children) < 200, len(hv.layout.rv.layout_manager.children)
print(f"huge folder: {load:.2f}s to open, longest frame {worst*1000:.0f} ms, {len(hv.layout.rv.layout_manager.children)} tiles built")
assert worst < 1.0, worst                                                  # the window never froze
pb.SORT[0] = "date"; hv._trigger_update(); assert wait(lambda: ready(hv) and len(hv.layout.data) >= 15000, 20)
pb.SORT[0] = "name"
hv._query = "clip_0000"; hv._trigger_update()
assert wait(lambda: ready(hv) and len(names(hv)) == 10, 20), len(names(hv))
print("picker views OK")
