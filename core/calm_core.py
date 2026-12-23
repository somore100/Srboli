# core/calm_core.py - three small, unhurried games: dig a path for a ball, squish a soft
# toy, wipe a dirty window. Original, with no timers or scores to lose. No Kivy.
import math
import random

EMPTY, SAND, STONE = 0, 1, 2


class Sand:
    """Dig through the sand so the ball can roll down into the cup. Row 0 is the top."""

    def __init__(self, level=1, cols=18, rows=24, rng=None):
        self.level, self.cols, self.rows = level, cols, rows
        rng = rng or random.Random()
        while True:
            self._make(rng)
            if self.solvable():
                break

    def _make(self, rng):
        self.grid = [[SAND] * self.cols for _ in range(self.rows)]
        for r in (0, 1):
            self.grid[r] = [EMPTY] * self.cols
        self.ball = (rng.randrange(2, self.cols - 2), 0)
        cup = rng.randrange(2, self.cols - 2)
        self.cup = (cup, self.rows - 1)
        for _ in range(min(4 + self.level * 2, 22)):        # ledges of stone
            r = rng.randrange(4, self.rows - 3)
            start = rng.randrange(0, self.cols - 3)
            for c in range(start, min(self.cols, start + rng.randrange(2, 6))):
                self.grid[r][c] = STONE
        self.grid[self.rows - 1][cup] = EMPTY

    def moves(self, c, r):
        for dc in (0, -1, 1):
            if 0 <= c + dc < self.cols and r + 1 < self.rows:
                yield c + dc, r + 1

    def solvable(self):
        """Is there a way down (straight or slanting) with every bit of sand dug?"""
        seen, todo = {self.ball}, [self.ball]
        while todo:
            for c, r in self.moves(*todo.pop()):
                if self.grid[r][c] != STONE and (c, r) not in seen:
                    seen.add((c, r))
                    todo.append((c, r))
        return self.cup in seen

    def dig(self, col, row, radius=1.2):
        dug = 0
        reach = int(radius) + 1
        for r in range(int(row) - reach, int(row) + reach + 1):
            for c in range(int(col) - reach, int(col) + reach + 1):
                if (0 <= c < self.cols and 0 <= r < self.rows and self.grid[r][c] == SAND
                        and math.hypot(c + 0.5 - col, r + 0.5 - row) <= radius):
                    self.grid[r][c] = EMPTY
                    dug += 1
        return dug

    def step(self):
        """The ball falls one cell if it can. A slant goes toward the cup first."""
        c, r = self.ball
        toward = 1 if self.cup[0] > c else -1
        for dc in (0, toward, -toward):
            x, y = c + dc, r + 1
            if 0 <= x < self.cols and y < self.rows and self.grid[y][x] == EMPTY:
                self.ball = (x, y)
                return True
        return False

    @property
    def won(self):
        return self.ball == self.cup

    @property
    def missed(self):
        return self.ball[1] == self.rows - 1 and not self.won


class Blob:
    """A soft toy: a ring of points on springs round a circle of radius 1."""

    def __init__(self, points=28):
        self.n = points
        self.off = [[0.0, 0.0] for _ in range(points)]
        self.vel = [[0.0, 0.0] for _ in range(points)]
        self.held = None

    def rest(self, i):
        a = 2 * math.pi * i / self.n
        return math.cos(a), math.sin(a)

    def point(self, i):
        x, y = self.rest(i)
        return x + self.off[i][0], y + self.off[i][1]

    def grab(self, x, y):
        self.held = min(range(self.n), key=lambda i: math.dist(self.point(i), (x, y)))

    def drag(self, x, y):
        if self.held is None:
            return
        rx, ry = self.rest(self.held)
        dx, dy = x - rx, y - ry
        far = math.hypot(dx, dy)
        if far > 1.4:                                   # it stretches only so far
            dx, dy = dx * 1.4 / far, dy * 1.4 / far
        for k in range(-4, 5):                          # neighbours come along
            i = (self.held + k) % self.n
            share = 1 - abs(k) / 5
            self.off[i] = [dx * share, dy * share]
            self.vel[i] = [0.0, 0.0]

    def release(self):
        self.held = None

    def poke(self, x, y, strength=2.5):
        for i in range(self.n):
            px, py = self.point(i)
            d = math.dist((px, py), (x, y))
            if d < 1.0:
                push = strength * (1 - d)
                self.vel[i][0] -= px * push
                self.vel[i][1] -= py * push

    def step(self, dt=1 / 60):
        if self.held is not None:
            return
        dt = min(dt, 1 / 30)
        old = [o[:] for o in self.off]
        for i in range(self.n):
            for a in (0, 1):
                beside = (old[i - 1][a] + old[(i + 1) % self.n][a]) / 2
                force = -90 * old[i][a] + 220 * (beside - old[i][a]) - 5 * self.vel[i][a]
                self.vel[i][a] += force * dt
                self.off[i][a] += self.vel[i][a] * dt

    def moving(self):
        return max(abs(v) for pair in self.off + self.vel for v in pair) > 0.002


class Wipe:
    """A grid of grime to rub off."""

    DONE = 0.96             # the last specks go by themselves

    def __init__(self, cols=24, rows=30):
        self.cols, self.rows = cols, rows
        self.dirt = [[1.0] * cols for _ in range(rows)]

    def rub(self, col, row, radius=2.2):
        for r in range(max(0, int(row - radius)), min(self.rows, int(row + radius) + 1)):
            for c in range(max(0, int(col - radius)), min(self.cols, int(col + radius) + 1)):
                if math.hypot(c + 0.5 - col, r + 0.5 - row) <= radius:
                    self.dirt[r][c] = max(0.0, self.dirt[r][c] - 0.5)
        if self.clean() >= self.DONE:
            self.dirt = [[0.0] * self.cols for _ in range(self.rows)]

    def clean(self):
        total = sum(sum(row) for row in self.dirt)
        return 1 - total / (self.cols * self.rows)
