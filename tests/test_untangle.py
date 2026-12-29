# tests/test_untangle.py - xvfb-run -a python3 tests/test_untangle.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math, os, random, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import untangle_core as u

assert u.segments_cross((0, 0), (1, 1), (0, 1), (1, 0))
assert not u.segments_cross((0, 0), (1, 0), (0, 1), (1, 1))
assert u.segments_cross((0, 0), (1, 0), (0.5, 0), (0.5, 1))               # touching counts
square = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]
assert u.crossings(square) == (set(), 0) and u.roundness(square) == 100
bowtie = [square[0], square[2], square[1], square[3]]
assert u.crossings(bowtie)[1] == 1 and u.roundness(bowtie) == 0
for name, n in u.LEVELS:
    pts = u.new_game(n, random.Random(n))
    assert len(pts) == n and u.crossings(pts)[1] >= n // 2, (name, u.crossings(pts)[1])
    assert all(0 < x < 1 and 0 < y < 1 for x, y in pts)
w = u.pull_weights(14, 3, 0.1)
assert w[3] == 1.0 and 0 < w[2] < 1 and 0 < w[4] < 1 and w[2] > w[1] > w[0] and 9 not in w, w
assert u.moved(square, {0: 1.0, 1: 0.5}, 0.1, 0)[1][0] - 0.85 < 1e-9 and u.moved(square, {0: 1}, -5, 0)[0][0] > 0

from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from screens.untangle_screen import UntangleScreen


class T:
    n = 0
    def __init__(self, x, y):
        T.n += 1; self.uid = T.n; self.pos = (x, y); self.grab_current = None
    def grab(self, w): self.grab_current = w
    def ungrab(self, w): self.grab_current = None
    @property
    def x(self): return self.pos[0]
    @property
    def y(self): return self.pos[1]


sc = UntangleScreen(name="untangle")
Window.add_widget(sc)
for _ in range(8):
    EventLoop.idle()
b = sc.board
assert b.width > 200 and b.height > 200 and len(b.points) == 8 and b.count > 0, (b.size, b.count)

def drag(a, to):
    t = T(*a)
    if not b.on_touch_down(t):
        return False
    t.pos = to; b.on_touch_move(t); b.on_touch_up(t)
    return True

# move every point onto a circle: that solves it
for i in range(len(b.points)):
    a = i / len(b.points) * 2 * math.pi
    goal = b._px((0.5 + 0.4 * math.cos(a), 0.5 + 0.4 * math.sin(a)))
    start = b._px(b.points[i])
    if math.dist(start, goal) > 1:
        t = T(*start)
        b._weights = None
        assert b.on_touch_down(t)
        b._weights = {i: 1.0}                                     # the point itself, even if another sits close
        t.pos = goal; b.on_touch_move(t); b.on_touch_up(t)
    if b.solved:
        break
assert b.count == 0 and b.solved, b.count
assert sc.status.text.startswith("Untangled") and "Roundness" in sc.status.text, sc.status.text
assert sc.best()[sc.level] >= 0
first = sc.best()[sc.level]
assert drag(b._px(b.points[0]), (b.center_x, b.center_y))          # still movable when green
sc.board.take_back()
assert sc.best()[sc.level] == first

sc.flip_mode(); assert b.mode == "pull"
sc.new("Normal"); assert len(b.points) == 14 and b.moves == 0
before = list(b.points)
mid = b._px(((before[0][0] + before[1][0]) / 2, (before[0][1] + before[1][1]) / 2))
assert sc.level_sp.text == "Normal"
assert drag(mid, (mid[0] + 40, mid[1] + 20))
changed = [i for i in range(14) if b.points[i] != before[i]]
assert len(changed) >= 4 and b.moves == 1, changed                 # pulling takes neighbours along
sc.board.take_back(); assert b.points == before and b.moves == 0
# watching: ends solved, records nothing
for kind in ("Loop", "Net"):
    sc.kind_sp.text = kind
    sc.level_sp.text = "Huge"
    assert b.count > 0 and b.loop == (kind == "Loop")
    kept = sc.best()
    b.watch()
    assert b.watching and sc.watch_btn.text == "Stop"
    for _ in range(2000):
        if not b.watching:
            break
        b.watch_step(0.2)
    assert not b.watching and b.solved and b.count == 0, (kind, b.count)
    assert "Solved for you" in sc.status.text and sc.best() == kept, sc.status.text
    assert ("Roundness" in sc.status.text) == (kind == "Loop")
    b.take_back()
    assert b.count > 0 and not b.solved
b.watch()
assert drag(b._px(b.points[0]), (b.center_x, b.center_y)) and not b.watching   # a touch takes over

# nets: solvable, several lines per point, pulling works
for name, n in u.NET_LEVELS:
    for seed in range(10):
        pts, lines, sol = u.new_net(n, random.Random(seed))
        assert u.crossings(sol, lines)[1] == 0 and u.crossings(pts, lines)[1] > 0, (name, seed)
        assert all(sum(k in e for e in lines) >= 2 for k in range(n)), (name, seed)
        assert len(lines) > n or n < 6
assert u.crossings([(0.1, 0.1), (0.9, 0.1), (0.5, 0.1)], [(0, 1), (0, 2)])[1] == 1   # lying on top
assert u.crossings([(0.1, 0.1), (0.9, 0.1), (0.5, 0.5)], [(0, 1), (0, 2)])[1] == 0
sc.new("Easy"); assert b.mode == "pull" and not b.loop
before, (i, j) = list(b.points), b.lines[0]
mid = b._px(((before[i][0] + before[j][0]) / 2, (before[i][1] + before[j][1]) / 2))
assert drag(mid, (mid[0] + 30, mid[1] + 15)) and b.moves == 1
# on a tall board the circle must be round on screen, and then every point lights up
tall = (400.0, 900.0)
pts = u.circle_for(u.new_game(14, random.Random(3)), tall)
assert u.roundness(pts, tall) == 100 and u.even_points(pts, tall) == set(range(14))
assert u.roundness(pts) < 90
dented = [(0.5, 0.5)] + pts[1:]
assert 0 not in u.even_points(dented, tall) and len(u.even_points(dented, tall)) < 14
assert u.even_points([square[0], square[2], square[1], square[3]]) == set()
sc.kind_sp.text = "Loop"; b.watch()
while b.watching:
    b.watch_step(0.2)
assert len(b.even()) == len(b.points) and "perfect circle" in sc.status.text, sc.status.text
print("untangle OK")
