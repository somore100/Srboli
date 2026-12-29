# Deep search: by name, contents (text, office files, PDF), size and date. The first
# part needs no Kivy; the popup is checked when there is a display.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import file_search_core as f                         # noqa: E402

root = tempfile.mkdtemp()


def make(rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as out:
        out.write(data)
    return path


note = make("Notes/shopping.txt", b"bread\nplease buy Milk today\n")
wide = make("Notes/wide.txt", "remember the milk".encode("utf-16"))
old = make("old/Report.TXT", b"nothing here")
os.utime(old, (time.time() - 90 * 86400,) * 2)
make("program.bin", b"\0\0milk\0")
make(".secret/milk.txt", b"milk")
big = make("big.dat", b"x" * 2_000_000)
office = os.path.join(root, "plan.docx")
with zipfile.ZipFile(office, "w") as z:
    z.writestr("word/document.xml", "<w:p><w:r><w:t>Oat </w:t></w:r><w:r><w:t>milk</w:t></w:r></w:p>")


def names(**kw):
    return [os.path.relpath(p, root).replace(os.sep, "/") for p, *_ in f.search(root, **kw).hits]


assert names(name="report") == ["old/Report.TXT"]
assert names(name="*.txt") == ["Notes/shopping.txt", "Notes/wide.txt", "old/Report.TXT"]
assert names(name="note") == ["Notes"]                       # folders, by name only
assert sorted(names(text="MILK")) == ["Notes/shopping.txt", "Notes/wide.txt", "plan.docx"]
found = {os.path.basename(p): t for p, _s, _m, t in f.search(root, text="milk").hits}
assert found["shopping.txt"] == "line 2: please buy Milk today", found
assert found["plan.docx"] == "Oat milk", found
assert names(text="milk", name="*.docx") == ["plan.docx"]
assert names(min_size=1_000_000) == ["big.dat"]
assert "big.dat" not in names(max_size=1000)
assert "old/Report.TXT" not in names(newer_than=time.time() - 86400)
assert "old/Report.TXT" in names(name="rep", newer_than=time.time() - 100 * 86400)
assert ".secret/milk.txt" in names(text="milk", hidden=True)
assert f.search(root, name="t", limit=2).stopped == "limit"
assert f.search(root, name="t", cancelled=lambda: True).stopped == "cancelled"

f.MAX_READ = 100_000
r = f.search(root, text="x")
assert r.unread == 1 and not any(p.endswith("big.dat") for p, *_ in r.hits)
f.MAX_READ = 20_000_000
broken = make("broken.pdf", b"%PDF-1.4 not really")
assert f.look_inside(broken, "milk") is None

try:
    import kivy                                                # noqa: F401
    display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
except ImportError:
    display = None
if display:
    os.environ["KIVY_NO_ARGS"] = "1"
    from kivy.base import EventLoop
    from kivy.clock import Clock
    EventLoop.ensure_window()
    import app_data
    app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
    from screens.file_explorer_screen import FileExplorerScreen

    screen = FileExplorerScreen()
    screen.go(root)
    screen.search.text = "shop"
    popup = screen.deep_search()
    assert popup.name_in.text == "shop"

    def finish():
        end = time.time() + 8
        while popup._busy and time.time() < end:
            Clock.tick()
            time.sleep(0.01)
        Clock.tick()

    popup.start()
    finish()
    assert popup.status.text == "1 found.", popup.status.text
    popup.name_in.text = ""
    popup.text_in.text = "milk"
    popup.start()                               # folded away, so it doesn't count
    assert not popup._busy and "Type a name" in popup.status.text
    popup.toggle_advanced()
    popup.start()
    finish()
    assert popup.status.text.startswith("3 found. 1 couldn't"), popup.status.text   # broken.pdf
    assert len(popup.list_box.children) == 3
    menu = popup.choose(note)
    show = [w for w in menu.content.children if w.text == "Show in its folder"][0]
    show.dispatch("on_release")
    assert screen.folder == os.path.dirname(note)
print("file search: OK")
