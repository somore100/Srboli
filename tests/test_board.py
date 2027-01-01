# tests/test_board.py - Case Board: the engine and the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
os.environ.setdefault("KIVY_NO_ARGS", "1")

from core import board_core as core               # noqa: E402

# every preset builds, and its strings join cards that exist
for key in core.PRESETS:
    b = core.Board.from_preset(key)
    assert all(b.card(k["a"]) and b.card(k["b"]) for k in b.links), key
    assert b.style in core.STYLES

b = core.Board()
one = b.add("note", 0, 0, "one")
two = b.add("person", 300, 0, "two")
assert b.link(one["id"], two["id"]) and b.link(two["id"], one["id"]) is b.links[0]
assert len(b.links) == 1 and b.link(one["id"], one["id"]) is None
assert b.card_at(10, 10) is one and b.card_at(150, 0) is None
hangs = b.string_points(b.links[0])
middle = hangs[len(hangs) // 2]
assert middle[1] < b.pin(one)[1] - 5            # the string sags
assert b.link_at(*middle) is b.links[0] and b.link_at(0, 500) is None
b.edit_link(one["id"], two["id"], "knows", "blue")
assert b.links[0]["label"] == "knows" and b.links[0]["colour"] == "blue"
assert b.remove(two["id"]) and not b.links                 # its strings go with it
assert b.undo() and len(b.cards) == 2 and b.links[0]["label"] == "knows"
assert core.Board.from_dict(json.loads(json.dumps(b.to_dict()))).to_dict() == b.to_dict()

# damaged saves give what can still be read
bad = core.Board.from_dict({"style": "nope", "cards": [1, {"x": "far", "kind": "?", "id": "a"}],
                            "links": [{"a": "a", "b": "zz"}, "x"]})
assert bad.style == "cork" and len(bad.cards) == 1 and bad.cards[0]["x"] == 0 and not bad.links

# the board keeps its size until a card needs more room
wall = core.Board()
usual = wall.area()
far = wall.add("note", 0, 0, "x")
assert wall.area() == usual
wall.move(far["id"], 2000, -1500)
left, bottom, right, top = wall.area()
assert right >= 2075 and bottom <= -1555 and (left, top) == (usual[0], usual[3])

folder = tempfile.mkdtemp()
store = core.Store(folder)
assert store.current.name == "Detective case"
assert store.new("case").name == "Detective case 2"
store.rename("Detective case")
assert store.current.name == "Detective case 2"
store.save()
assert core.Store(folder).current.name == "Detective case 2"
store.delete()
store.delete()
assert len(store.boards) == 1 and store.current.name == "Blank board"
print("board engine OK")

# ── the screen
from kivy.base import EventLoop                    # noqa: E402
from kivy.core.window import Window                # noqa: E402

from screens.board_screen import BoardScreen       # noqa: E402

screen = BoardScreen(name="board")
Window.add_widget(screen)
screen.on_pre_enter()
for _ in range(10):
    EventLoop.idle()
view, board = screen.view, screen.board
assert view.width > 300 and view.height > 200, view.size


def touch(x, y, to=None):
    t = SimpleNamespace(pos=(x, y), x=x, y=y, px=x, py=y, dx=0, dy=0, button="left",
                        is_double_tap=False, grab_current=None)
    if to is None:
        t.button = None                 # a finger on a touch screen has no button
    t.grab = lambda w: setattr(t, "grab_current", w)
    t.ungrab = lambda w: setattr(t, "grab_current", None)
    view.on_touch_down(t)
    if to:
        t.dx, t.dy, t.x, t.y, t.pos = to[0] - x, to[1] - y, to[0], to[1], to
        view.on_touch_move(t)
    view.on_touch_up(t)


cards = len(board.cards)
note = screen.add_card("note")
assert len(board.cards) == cards + 1 and screen.chosen == note["id"]
touch(*view.to_screen(note["x"], note["y"]))
assert screen.chosen == note["id"]
at = view.to_screen(note["x"], note["y"])
touch(*at, to=(at[0] + 40, at[1] + 20))
assert note["x"] > view.cx - 100 and screen.chosen == note["id"]
screen.undo()
assert len(board.cards) == cards + 1            # the move was undone, not the card
first = board.cards[0]
screen.toggle_link()
note = board.cards[-1]
screen.tap_card(first["id"])
screen.tap_card(note["id"])
assert board.find_link(first["id"], note["id"])
screen.toggle_link()
screen.tap_link(board.find_link(first["id"], note["id"]))
popup = screen.edit_chosen()
popup.inputs[0].text = "why"
popup.ok.dispatch("on_release")
assert board.find_link(first["id"], note["id"])["label"] == "why"
screen.remove_chosen()
assert not board.find_link(first["id"], note["id"])

# shift-click ties the chosen card to others, and it stays chosen
spare = [board.add("note", x, -330, "s") for x in (-200, 0, 200)]
screen.tap_card(spare[0]["id"])
view.fit()
Window._modifiers = ["shift"]
for other in spare[1:]:
    touch(*view.to_screen(other["x"], other["y"]))
Window._modifiers = []
assert all(board.find_link(spare[0]["id"], o["id"]) for o in spare[1:])
assert screen.chosen == spare[0]["id"]

# Ctrl+C then Ctrl+V
count = len(board.cards)
assert screen._key(Window, 99, 0, "c", ["ctrl"]) and screen._key(Window, 118, 0, "v", ["ctrl"])
pasted = board.card(screen.chosen)
assert len(board.cards) == count + 1 and pasted["title"] == "s" and pasted["id"] != spare[0]["id"]
away = screen.paste_card((900, 900))
assert (away["x"], away["y"]) == (900, 900) and board.area()[2] > 900

# zoomed out as far as it goes, the board still fills the view
view.zoom_at(0.001, *view.center)
assert abs(view.zoom - view.min_zoom()) < 1e-6
left, bottom, right, top = board.area()
sx, sy = view.to_screen(left, bottom)
ex, ey = view.to_screen(right, top)
assert max((ex - sx) / view.width, (ey - sy) / view.height) > 0.85

from PIL import Image                             # noqa: E402
picture = os.path.join(tempfile.mkdtemp(), "face.jpg")
Image.new("RGB", (1600, 900), (200, 40, 40)).save(picture)
name = screen.import_picture(picture)
assert name and screen.add_card("photo", name)["image"] == name
assert screen.import_picture(__file__) == ""

for style in core.STYLES.values():
    screen.style_pick.text = style["label"]
    EventLoop.idle()
zoom = view.zoom
view.zoom_at(2, *view.center)
assert view.zoom > zoom and not view.auto_fit
saved = screen.export()
assert saved and Image.open(saved).size[0] > 500, saved
os.remove(saved)
again = BoardScreen(name="b2")
again.on_pre_enter()
assert again.board.name == board.name and len(again.board.cards) == len(board.cards)
print("board screen OK")
