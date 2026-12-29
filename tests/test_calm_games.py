# Little Games: the ball can always get there, the toy settles, the window comes clean.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import sys
import tempfile
# the squish switches are saved: never into the real settings
os.environ.setdefault("SRBOLI_CONFIG_FILE", os.path.join(tempfile.mkdtemp(), "c.json"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import calm_core as c                          # noqa: E402

for seed in range(30):
    s = c.Sand(level=1 + seed % 10, rng=random.Random(seed))
    assert s.solvable() and s.grid[s.cup[1]][s.cup[0]] == c.EMPTY
s = c.Sand(rng=random.Random(1))
for row in s.grid:                                       # an open shaft: straight down
    row[:] = [c.EMPTY] * s.cols
s.cup = (s.ball[0], s.rows - 1)
while s.step():
    pass
assert s.won and not s.missed
s = c.Sand(rng=random.Random(2))
start = s.ball
while s.step():
    pass
assert not s.won and s.ball[1] == 1                      # sand holds it until you dig
assert s.dig(s.ball[0] + 0.5, 3, radius=1.5) > 0 and s.step()

# a ledge: the ball rolls off it instead of sitting there
s = c.Sand(rng=random.Random(3))
s.grid = [[c.EMPTY] * s.cols for _ in range(s.rows)]
s.ball, s.cup = (8, 4), (8, s.rows - 1)
for col in range(6, 12):
    s.grid[5][col] = c.STONE
for _ in range(200):
    if not s.step():
        break
assert s.won, s.ball
s.ball, s.cup = (3, s.rows - 1), (9, s.rows - 1)          # along the floor into the cup
while s.step():
    pass
assert s.won
s = c.Sand(rng=random.Random(4))
s.grid = [[c.EMPTY] * s.cols for _ in range(s.rows)]
s.ball, s.cup = (5, 4), (12, s.rows - 1)
s.grid[4][4] = s.grid[4][6] = c.STONE
for col in (4, 5, 6):
    s.grid[5][col] = c.STONE
assert not s.step() and s.stuck

b = c.Blob()
b.grab(1, 1.0, 0.0)
b.drag(1, 5.0, 0.0)                                        # stretches only so far
assert abs(b.point(0)[0] - 2.0) < 1e-6, b.point(0)
b.grab(2, -1.0, 0.0)
b.drag(1, 0.2, 0.0)
b.drag(2, -0.2, 0.0)                                       # squeezed from both sides
ring = b.shape()
assert ring[0][0] < 0.7 and ring[b.n // 2][0] > -0.7 and ring[b.n // 4][1] > 1.02, ring
b.drag(1, -9, 0.0)
assert b.point(0)[0] > 0.3                                 # never through the middle
b.release(1)
b.release(2)
for feel in range(len(c.Blob.FEELS)):
    b.feel = feel
    b.poke(0.3, 0.2)
    b.step()
    assert b.moving()
    for _ in range(1200):
        b.step()
    assert not b.moving(), feel

b = c.Blob()                                               # holding it down flattens it
b.grab(1, 0.0, 1.0)
for _ in range(120):
    b.step()
ring = b.shape()
tall = max(y for _x, y in ring) - min(y for _x, y in ring)
wide = max(x for x, _y in ring) - min(x for x, _y in ring)
assert tall < 1.8 and wide > 2.1 and min(y for _x, y in ring) < -0.9, (tall, wide)
bulges = b.lobes()                                         # out between the fingers
assert len(bulges) == 3 and min(y for _x, y, _r in bulges) < -0.8, bulges
assert all(r > 0.25 for _x, _y, r in bulges)
b.grab(2, 0.0, -1.0)                                       # a second finger: two sides left
for _ in range(120):
    b.step()
assert len(b.lobes()) == 2 and all(abs(x) > 0.8 for x, _y, _r in b.lobes()), b.lobes()
b.release(2)
b.release(1)
for _ in range(1200):
    b.step()
assert not b.moving() and abs(b.flat) < 0.01 and not b.lobes()

from core import pipes_core as p                          # noqa: E402

assert p.turned(p.N) == p.E and p.turned(p.W) == p.N and p.turned(p.N | p.E, 4) == p.N | p.E
for level in range(1, 10):
    t = p.Turn(level, rng=random.Random(level))
    assert not t.solved and t.source in t.fed()
    answer = p.Turn(level, rng=random.Random(level))._tree(random.Random(level))
    assert all(0 < bin(m).count("1") < 4 for row in answer for m in row)
    t.grid = answer
    assert t.solved, level
    j = p.Join(level, rng=random.Random(level))
    cells = [x for path in j.answer for x in path]
    assert len(cells) == len(set(cells)) == j.cols * j.rows
    for path in j.answer:                                   # the answer can be drawn
        j.start(path[0])
        for cell in path[1:]:
            j.extend(cell)
        j.stop()
    assert j.solved, level
j = p.Join(1, rng=random.Random(1))
first = j.answer[0]
j.start(first[0])
j.extend(first[-1])
j.extend(j.answer[1][0])                                    # cannot run over another dot
assert j.answer[1][0] not in j.paths[0]
j.start(first[0])
assert j.paths[0] == [first[0]]

w = c.Wipe()
assert w.clean() == 0
for row in range(0, w.rows + 2, 2):
    for col in range(0, w.cols + 2, 2):
        w.rub(col, row)
        w.rub(col, row)
assert w.clean() == 1

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("calm games: OK (screen part needs a display)")
    sys.exit(0)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from screens.calm_games_screen import CalmGamesScreen    # noqa: E402


class T:
    _n = 0

    def __init__(self, x, y):
        T._n += 1
        self.uid, self.pos, self.grab_current = T._n, (x, y), None

    def grab(self, w):
        self.grab_current = w

    def ungrab(self, w):
        self.grab_current = None


sc = CalmGamesScreen(name="calm_games")
Window.add_widget(sc)
sc.size = Window.size
for _ in range(5):
    Clock.tick()
sc.on_enter()
for key in ("sand", "squish", "wipe", "pipes"):
    sc.show_game(key)
    for _ in range(3):
        Clock.tick()
    g = sc.game
    assert g.height > 150, (key, g.size)
    t = T(g.center_x + g.width * 0.05, g.center_y)
    assert g.on_touch_down(t)
    t.pos = (t.pos[0] + 30, t.pos[1] - 30)
    g.on_touch_move(t)
    g.on_touch_up(t)
    g.tick(0.2)
    g.next()
    g.fresh()
sc.show_game("sand")                                        # dug out: the ball glides in
g = sc.game
g.fresh()
g.sand.grid = [[c.EMPTY] * g.sand.cols for _ in range(g.sand.rows)]
for _ in range(900):
    g.tick(1 / 60)
    assert abs(g.at[0] - g.sand.ball[0]) <= 1.5 and abs(g.at[1] - g.sand.ball[1]) <= 1.5
assert g.sand.won or g.sand.stuck or g.sand.ball[1] >= g.sand.cup[1], (g.sand.ball, g.sand.cup)
assert g.at == [float(v) for v in g.sand.ball]
sc.show_game("squish")
assert sc.extra.children and sc.extra.height > 0
g = sc.game
assert [t.split(":")[0] for t, _f in g.controls()] == ["Feel", "Face", "Bubbles"]
drawn = len(g.canvas.children)
g.controls()[1][1]()                                        # no face: less is drawn
assert not g.face and len(g.canvas.children) < drawn
g.controls()[2][1]()
again = type(g)(lambda text: None)
again.fresh()
assert not again.face and not again.bulging                 # remembered
g.controls()[1][1]()
g.controls()[2][1]()
a, b2 = T(g.center_x - g.radius(), g.center_y), T(g.center_x + g.radius(), g.center_y)
assert g.on_touch_down(a) and g.on_touch_down(b2) and len(g.blob.holds) == 2
g.on_touch_up(a)
g.on_touch_up(b2)
assert not g.blob.holds
sc.show_game("wipe")
for _ in range(4):                                          # every scene draws
    sc.game.next()
    sc.game.rub(sc.game.center_x, sc.game.center_y)
    sc.game.draw()
sc.show_game("pipes")
for _ in range(2):                                          # Turn and Join, both looks
    for _ in range(2):
        g = sc.game
        x, y = g.corner(0, 0)
        t = T(x + g.cell() / 2, y + g.cell() / 2)
        assert g.on_touch_down(t)
        g.on_touch_up(t)
        g.change_look()
    g.change_mode()
sc.on_leave()
assert sc._ev is None
print("calm games: OK")
