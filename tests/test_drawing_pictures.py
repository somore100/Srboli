# Pictures on a page (copy, move, resize, undo, save) and the compact Drawing toolbar.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from PIL import Image                                    # noqa: E402
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import drawing_core as d                       # noqa: E402

src = os.path.join(tempfile.mkdtemp(), "photo.jpg")
e = Image.Exif()
e[0x0112] = 6                                            # taken sideways
Image.new("RGB", (400, 200), (10, 200, 10)).save(src, exif=e)
folder = tempfile.mkdtemp()
pics = os.path.join(folder, "pictures")
name, size = d.import_picture(src, pics)
assert size == (200, 400) and os.path.exists(os.path.join(pics, name))
assert d.import_picture(src, pics)[0] != name            # never written over

page = d.Drawing((300, 300))
page.picture_dir = pics
ident = page.add_picture(name, size)
x, y, w, h = d.box(page.picture(ident)["points"])
assert (round(w), round(h)) == (120, 240) and round(x + w / 2) == 150
assert page.picture_at((150, 150)) == ident and page.picture_at((5, 5)) is None
page.place(ident, [(0, 0), (60, 120)])
assert d.box(page.visible(live=True)[0]["points"])[2] == 60
assert d.box(page.picture(ident)["points"])[2] == 120    # not kept until the finger lifts
page.end()
assert d.box(page.picture(ident)["points"]) == (0, 0, 60, 120)
page.place(ident, page.picture(ident)["points"])
assert page.end() is None                                # a tap is not a step to undo
os.remove(src)                                           # the page has its own copy
assert page.render().getpixel((30, 60))[1] > 150
page.undo()
assert round(d.box(page.picture(ident)["points"])[2]) == 120
page.redo()
assert page.remove_picture(ident) and page.is_empty()
page.undo()
assert page.picture(ident)
path = os.path.join(folder, "notebook.json")
d.save_pages(path, [page], 0)
back = d.load_pages(path)[0][0]
assert back.strokes == [dict(x, points=back.strokes[i]["points"]) for i, x in enumerate(page.strokes)]
assert back.picture_dir == pics and back.render().getpixel((30, 60))[1] > 150
bad = page.to_dict()
bad["strokes"][0]["file"] = "../../secret.png"
try:
    d.Drawing.from_dict(bad)
    raise AssertionError("a path was accepted")
except ValueError:
    pass

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("drawing pictures: OK (screen part needs a display)")
    sys.exit(0)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from screens import send_to                              # noqa: E402
from screens.drawing_screen import DrawingScreen         # noqa: E402


class T:
    def __init__(self, pos):
        self.pos, self.grab_current = pos, None

    x = property(lambda self: self.pos[0])
    y = property(lambda self: self.pos[1])

    def grab(self, w):
        self.grab_current = w

    def ungrab(self, w):
        self.grab_current = None


def drag(c, a, b):
    touch = T(c.to_widget(*a))
    c.on_touch_down(touch)
    touch.pos = c.to_widget(*b)
    c.on_touch_move(touch)
    c.on_touch_up(touch)


def screen():
    sc = DrawingScreen()
    Window.add_widget(sc)
    sc.size = Window.size
    for _ in range(5):
        Clock.tick()
    return sc


shot = os.path.join(tempfile.mkdtemp(), "a.png")
Image.new("RGB", (100, 80), (200, 0, 0)).save(shot)
assert any(c[:2] == ("drawing", "add_pictures") for c in send_to.targets([shot]))
sc = screen()
c = sc.canvas_w
assert not sc.more_open and sc.more.parent is None
sc.add_pictures([shot])
assert c.tool == "move" and c.selected and sc.remove_btn.parent and sc.size_row.parent is None
first = d.box(c.drawing.picture(c.selected)["points"])
mid = (first[0] + first[2] / 2, first[1] + first[3] / 2)
drag(c, mid, (mid[0] + 30, mid[1] + 20))
moved = d.box(c.drawing.picture(c.selected)["points"])
assert (round(moved[0] - first[0]), round(moved[1] - first[1])) == (30, 20)
corner = (moved[0] + moved[2], moved[1] + moved[3])
drag(c, corner, (corner[0] + moved[2], corner[1] + moved[3]))
bigger = d.box(c.drawing.picture(c.selected)["points"])
assert round(bigger[2]) == round(2 * moved[2]) and round(bigger[3]) == round(2 * moved[3])
drag(c, (2, 2), (2, 2))                                  # empty space lets go of it
assert c.selected is None and sc.size_row.parent and len(c.drawing.strokes) == 3
sc.set_tool("brush")
drag(c, mid, (mid[0] + 40, mid[1]))                      # drawing goes on top
assert [s["tool"] for s in c.drawing.visible()] == ["image", "brush"]
sc.set_tool("move")
c.select(c.drawing.pictures()[0]["id"])
sc.remove_picture()
assert not c.drawing.pictures()
sc.undo()
assert c.drawing.pictures()
sc.show_more(True)
Clock.tick()
assert sc.more.parent and c.height > 100
sc.keep()
again = screen()
assert again.more_open and again.canvas_w.drawing.pictures()
print("drawing pictures: OK")
count = len(again.pages)
again.next_page()                                        # past a used page: a fresh one
assert len(again.pages) == count + 1 and again.canvas_w.drawing.is_empty()
again.next_page()                                        # but no pile of empty ones
assert len(again.pages) == count + 1
print("drawing pages: OK")
