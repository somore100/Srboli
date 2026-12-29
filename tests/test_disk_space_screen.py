# tests/test_disk_space_screen.py - xvfb-run -a python3 tests/test_disk_space_screen.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.clock import Clock
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from screens.disk_space_screen import DiskSpaceScreen

def pump(cond, secs=8):
    t = time.time()
    while not cond() and time.time() - t < secs:
        Clock.tick(); time.sleep(0.01)
    return cond()

r = tempfile.mkdtemp()
def mk(rel, size):
    p = os.path.join(r, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "wb").write(b"x" * size)
mk("big/a.mp4", 9000); mk("big/sub/b.jpg", 1000); mk("small/c.txt", 100)
s = DiskSpaceScreen()
texts = lambda: [b.text for b in s.list_box.children][::-1]
s.start(os.path.join(r, "nope")); assert "isn't a folder" in s.status.text and not s._busy
s.start(r); assert s._busy and s.scan_btn.text == "Stop"
assert pump(lambda: s.result is not None), "scan never finished"
assert not s._busy and s.scan_btn.text == "Scan" and "9.9 KB in 3 files" in s.summary.text, s.summary.text
rows = texts()
assert "[-]" in rows[0] and "big" in rows[0], rows          # the big folder opened by itself
assert any("sub" in t and t.startswith("    ") for t in rows), rows     # its child is indented under it
assert any("small" in t for t in rows) and any("a.mp4" in t or "files in this folder" in t for t in rows)
s.list_box.children[-1].dispatch("on_release")           # tap "big": it closes
rows = texts(); assert "[+]" in rows[0] and not any("sub" in t for t in rows), rows
s.open_all(); assert any("sub" in t for t in texts())
s.close_all(); assert len(texts()) == 2
s.open_big(); assert len(texts()) > 2
s.show_tab("files"); lines = texts()
assert "big" in lines[0] and "a.mp4" in lines[0] and "b.jpg" in lines[1], lines
assert s.nav.height == 0
s.show_tab("types"); assert "Video" in texts()[0] and "Pictures" in texts()[1]
s.show_tab("folders"); assert s.nav.height > 0
s.copy(); from kivy.core.clipboard import Clipboard
assert "Biggest files:" in Clipboard.paste()
s.start(r); assert pump(lambda: not s._busy) and s.result is not None
print("disk space screen: all ok")

# real bars, not characters, in the tree
assert not any("#" in t for t in texts())
assert any(getattr(b, "meter", 0) > 0 for b in s.list_box.children)
# what couldn't be read can be listed
s.result.errors, s.result.unread = 2, ["/x/locked", "/x/other"]
pop = s.show_unread(); assert pop is not None; pop.dismiss(animation=False)

# bars, columns and the map show the same folder; a tap goes in, Up comes back
from core import disk_usage_core as core
from screens import disk_views
s.size = (800, 700)
rects = core.squarify([6, 3, 2, 1], 0, 0, 120, 100)
assert [round(w * h) for _, _, w, h in rects] == [6000, 3000, 2000, 1000], rects
assert all(x >= -0.01 and y >= -0.01 and x + w <= 120.01 and y + h <= 100.01 for x, y, w, h in rects)
items = core.items(s.result.root)
assert [i[0] for i in items] == ["big", "small"] and items[0][2] == "folder", items
s.show_view("bars")
assert [w.item[0] for w in s.list_box.children][::-1] == ["big", "small"] and s.nav.height == 0
s.list_box.children[-1].on_pick(items[0])
assert s.at.name == "big" and not s.up_btn.disabled
assert sorted(w.item[0] for w in s.list_box.children) == ["a.mp4", "sub"]
s.go_up(); assert s.at is s.result.root and s.up_btn.disabled
for view, cls in (("columns", disk_views.Columns), ("map", disk_views.TreeMap)):
    s.show_view(view)
    picture = s.holder.children[0]
    assert isinstance(picture, cls)
    picture.pos, picture.size = (0, 0), (600, 400)
    picture.redraw()
    names = [i[0] for _, i in picture.hits]
    assert "big" in names and "small" in names, (view, names)
    if view == "map":
        assert "a.mp4" in names, names              # the folder shows what is inside it
s.show_tab("types"); assert s.holder.children[0] is s.scroller and s.view_row.height == 0
s.show_view("tree"); assert any("sub" in t or "big" in t for t in texts())
print("disk space views: all ok")
