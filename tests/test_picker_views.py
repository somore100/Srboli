# tests/test_picker_views.py - xvfb-run -a python3 tests/test_picker_views.py  (kivy screens.)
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

def names(box_chooser):
    return [os.path.basename(e.path) for e in box_chooser._items if isinstance(e, pb.IconEntry) and e.path.strip("/") != ".."]

def make(cls):
    box = BoxLayout(orientation="vertical", size=Window.size)
    ch = cls(path=d)
    box.add_widget(ch)
    Window.add_widget(box)
    assert wait(lambda: ch._items and ch._gitems is None), "loading never finished"
    return box, ch

# ---- picture view: tiles, sorted by name with folders first
box, ch = make(fc.FileChooserIconView)
assert ch.layout.VIEWNAME == "icon"
assert names(ch) == ["folder", "aaa.mp4", "bbb.txt", "ccc.zip", "pic.png"], names(ch)
assert any(isinstance(w, pb.PathBar) for w in box.children) and any(isinstance(w, pb.PreviewBar) for w in box.children)
bar = next(w for w in box.children if isinstance(w, pb.PathBar))
assert "Icons" in bar._view_btn.text and "Name" in bar._sort_btn.text

# the picture gets a real thumbnail, other files keep their type icon
pic = next(e for e in ch._items if e.path.endswith("pic.png"))
icon_tex = pb._icon_texture("image")
assert wait(lambda: pic._img.texture is not icon_tex), "no thumbnail arrived"
txt = next(e for e in ch._items if e.path.endswith("bbb.txt"))
assert txt._img.texture is pb._icon_texture("text")

# ---- sorting: folders stay first, then by the chosen order
def sorted_by(mode, want):
    pb.SORT[0] = mode; ch._trigger_update()
    assert wait(lambda: names(ch) == want), (mode, names(ch), want)

sizes = {n: os.path.getsize(os.path.join(d, n)) for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))}
sorted_by("date", ["folder", "pic.png", "aaa.mp4", "ccc.zip", "bbb.txt"])               # newest first
sorted_by("size", ["folder"] + sorted(sizes, key=lambda n: (-sizes[n], n)))             # largest first
sorted_by("type", ["folder", "aaa.mp4", "pic.png", "bbb.txt", "ccc.zip"])               # by extension
sorted_by("name", ["folder", "aaa.mp4", "bbb.txt", "ccc.zip", "pic.png"])

# ---- switching to Kivy's list and back keeps working
ch.set_view("list"); assert wait(lambda: ch._gitems is None and ch._items and not isinstance(ch._items[0], pb.IconEntry))
assert ch.layout.VIEWNAME == "list"
ch.set_view("icon"); assert wait(lambda: ch._items and isinstance(ch._items[0], pb.IconEntry) and ch._gitems is None)
assert names(ch)[1] == "aaa.mp4"

# ---- search: this folder narrows the list as you type
ch.toggle_search(); assert ch._search.shown
ch._search._input.text = "aa"
assert wait(lambda: names(ch) == ["aaa.mp4"], 5), names(ch)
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
assert wait(lambda: ch.path == sub and ch._gitems is None), ch.path
pops[0].dismiss()

# ---- the list-based pickers get the same bars, and a big folder opens in pieces and completes
big = tempfile.mkdtemp()
for i in range(700):
    open(os.path.join(big, f"f{i:04d}.txt"), "w").close()
box2 = BoxLayout(orientation="vertical", size=Window.size)
lv = fc.FileChooserListView(path=big)
box2.add_widget(lv); Window.add_widget(box2)
assert wait(lambda: any(isinstance(w, pb.PathBar) for w in box2.children) and any(isinstance(w, pb.PreviewBar) for w in box2.children))
assert wait(lambda: lv._gitems is None and len(lv._items) >= 700, 30), len(lv._items)
lv.set_view("icon")
assert wait(lambda: lv._gitems is None and len(lv._items) >= 700 and isinstance(lv._items[0], pb.IconEntry), 30)
print("picker views OK")
