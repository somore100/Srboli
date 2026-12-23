# Little Games: the ball can always get there, the toy settles, the window comes clean.
import os
import random
import sys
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

b = c.Blob()
b.grab(1.0, 0.0)
b.drag(5.0, 0.0)
assert abs(b.point(b.held)[0] - 2.4) < 1e-6              # stretches only so far
b.release()
for _ in range(600):
    b.step()
assert not b.moving()
b.poke(0.3, 0.2)
b.step()
assert b.moving()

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
    def __init__(self, x, y):
        self.pos, self.grab_current = (x, y), None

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
for key in ("sand", "squish", "wipe"):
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
sc.on_leave()
assert sc._ev is None
print("calm games: OK")
