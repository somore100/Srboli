# core/calm_core.py - small, unhurried games: dig a path for a ball, squish a soft
# toy, wipe a dirty window. Original, with no timers or scores to lose. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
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
        """The ball falls one cell if it can, a slant going toward the cup first.
        On flat ground it rolls toward the nearest hole it can reach."""
        if self.won:
            return False
        c, r = self.ball
        toward = 1 if self.cup[0] > c else -1
        for dc in (0, toward, -toward):
            x, y = c + dc, r + 1
            if 0 <= x < self.cols and y < self.rows and self.grid[y][x] == EMPTY:
                self.ball = (x, y)
                return True
        way = self._roll_way(toward)
        if way:
            self.ball = (c + way, r)
            return True
        return False

    def _roll_way(self, toward):
        """-1 or 1 to roll along the row, 0 to stay."""
        c, r = self.ball
        floor = r == self.rows - 1          # the bottom row only leads to the cup
        open_ways = [toward, -toward]
        for far in range(1, self.cols):
            for way in list(open_ways):
                x = c + way * far
                if not (0 <= x < self.cols) or self.grid[r][x] != EMPTY:
                    open_ways.remove(way)
                elif (x, r) == self.cup if floor else self.grid[r + 1][x] == EMPTY:
                    return way
        return 0

    @property
    def stuck(self):
        """No amount of digging gets the ball to the cup from where it is."""
        seen, todo = {self.ball}, [self.ball]
        while todo:
            c, r = todo.pop()
            for x, y in list(self.moves(c, r)) + [(c - 1, r), (c + 1, r)]:
                if 0 <= x < self.cols and self.grid[y][x] != STONE and (x, y) not in seen:
                    seen.add((x, y))
                    todo.append((x, y))
        return self.cup not in seen

    @property
    def won(self):
        return self.ball == self.cup

    @property
    def missed(self):
        return self.ball[1] == self.rows - 1 and not self.won


class Blob:
    """A soft toy: a ring of points on springs round a circle of radius 1. Several
    fingers can hold it at once, so it can be squeezed from two sides."""

    FEELS = (("Firm", 200.0, 9.0, 0.6), ("Soft", 90.0, 5.0, 1.0),
             ("Jelly", 45.0, 2.2, 1.4))          # name, spring, damping, stretch

    def __init__(self, points=48, feel=1):
        self.n = points
        self.feel = feel
        self.off = [[0.0, 0.0] for _ in range(points)]
        self.vel = [[0.0, 0.0] for _ in range(points)]
        self.holds = {}                          # finger -> [index, start, moved by]
        # the whole toy flattening: how much, how fast that changes, and along what
        self.flat, self.flat_speed, self.axis = 0.0, 0.0, (0.0, 1.0)
        # what a grip squeezes out between the fingers: how far, and in which directions
        self.grip, self.grip_speed, self.held = 0.0, 0.0, 0.0
        self.spots = []                          # [(angle, size)]

    def rest(self, i):
        a = 2 * math.pi * i / self.n
        return math.cos(a), math.sin(a)

    def point(self, i):
        x, y = self.rest(i)
        return x + self.off[i][0], y + self.off[i][1]

    def _near(self, i, j):
        """How much a hold on point i moves point j: a smooth bell, no corners."""
        gap = min((i - j) % self.n, (j - i) % self.n)
        return math.exp(-(gap / (self.n / 7)) ** 2)

    def _limit(self, i):
        """It stretches only so far, and no side can be pushed through the middle."""
        most = self.FEELS[self.feel][3]
        ox, oy = self.off[i]
        far = math.hypot(ox, oy)
        if far > most:
            ox, oy = ox * most / far, oy * most / far
        rx, ry = self.rest(i)
        inward = ox * rx + oy * ry
        if inward < -0.65:
            ox, oy = ox - rx * (inward + 0.65), oy - ry * (inward + 0.65)
        self.off[i] = [ox, oy]

    def grab(self, finger, x, y):
        i = round(math.atan2(y, x) / (2 * math.pi) * self.n) % self.n
        self.holds[finger] = [i, (x, y), (0.0, 0.0)]
        self._find_spots()

    def drag(self, finger, x, y):
        hold = self.holds.get(finger)
        if hold is None:
            return
        dx, dy = x - hold[1][0], y - hold[1][1]
        most = self.FEELS[self.feel][3]
        far = math.hypot(dx, dy)
        if far > most:
            dx, dy = dx * most / far, dy * most / far
        hold[2] = (dx, dy)
        self._follow()

    def _follow(self):
        for j in range(self.n):
            pulls = [(self._near(i, j), d) for i, _start, d in self.holds.values()]
            total = max(1.0, sum(w for w, _d in pulls))
            self.off[j] = [sum(w * d[a] for w, d in pulls) / total for a in (0, 1)]
            self.vel[j] = [0.0, 0.0]
            self._limit(j)

    def _press(self):
        """How flat the fingers want it, and along which line."""
        if not self.holds:
            return 0.0
        deep, most = 0.0, self.FEELS[self.feel][3]
        ax = ay = 0.0
        for i, _start, (dx, dy) in self.holds.values():
            rx, ry = self.rest(i)
            inward = -(dx * rx + dy * ry)
            deep += 0.22 + 0.45 * inward
            if ax * rx + ay * ry < 0:            # fingers from opposite sides squeeze
                rx, ry = -rx, -ry
            ax, ay = ax + rx, ay + ry
        far = math.hypot(ax, ay)
        if far:
            self.axis = (ax / far, ay / far)
        return max(-0.25, min(0.22 + 0.3 * most, deep)) * 0.75

    def warp(self, x, y):
        """Where a point of the toy is once flattened: shorter along the line of the
        push, wider across it. The side away from a single finger stays put."""
        ux, uy = self.axis
        along = x * ux + y * uy
        ax, ay = x - along * ux, y - along * uy
        wide = 1 / math.sqrt(1 - self.flat)
        along *= 1 - self.flat
        if len(self.holds) < 2:
            along -= self.flat * 0.7
        return along * ux + ax * wide, along * uy + ay * wide

    def release(self, finger):
        self.holds.pop(finger, None)
        if self.holds:
            self._find_spots()

    def _find_spots(self):
        """Where it comes out: opposite one finger, or in the gaps between several."""
        at = sorted(2 * math.pi * h[0] / self.n for h in self.holds.values())
        if len(at) == 1:
            self.spots = [(at[0] + math.radians(turn), size)
                          for turn, size in ((180, 0.5), (102, 0.4), (-118, 0.34))]
            return
        self.spots = []
        for a, b in zip(at, at[1:] + [at[0] + 2 * math.pi]):
            gap = b - a
            if gap > 0.7:
                self.spots.append((a + gap / 2, min(0.55, 0.26 + gap * 0.08)))

    def _swell(self):
        """It comes out further the longer and the more it is held."""
        if not self.holds:
            return 0.0
        most = {0: 0.6, 1: 1.0, 2: 1.15}[self.feel]
        return most * min(1.0, 0.4 + 0.45 * self.held + 0.2 * (len(self.holds) - 1))

    def lobes(self):
        """The bulges as (x, y, radius), in the same units as shape()."""
        g = self.grip
        if g < 0.05:
            return []
        out = []
        for angle, size in self.spots:
            far = 0.6 + 0.42 * g
            x, y = self.warp(math.cos(angle) * far, math.sin(angle) * far)
            out.append((x, y, size * g))
        return out

    def pulled(self):
        return any(d != (0.0, 0.0) for _i, _s, d in self.holds.values())

    def poke(self, x, y, strength=2.5):
        for i in range(self.n):
            px, py = self.point(i)
            d = math.dist((px, py), (x, y))
            if d < 1.0:
                push = strength * (1 - d)
                self.vel[i][0] -= px * push
                self.vel[i][1] -= py * push

    def step(self, dt=1 / 60):
        _name, spring, damping, _most = self.FEELS[self.feel]
        dt = min(dt, 1 / 30)
        want = self._press()
        self.flat_speed += ((want - self.flat) * spring * 1.3 - damping * 1.5 * self.flat_speed) * dt
        self.flat = max(-0.35, min(0.65, self.flat + self.flat_speed * dt))
        self.held = self.held + dt if self.holds else 0.0
        self.grip_speed += ((self._swell() - self.grip) * spring * 1.2
                            - damping * 1.6 * self.grip_speed) * dt
        self.grip = max(0.0, min(1.3, self.grip + self.grip_speed * dt))
        if self.pulled():
            return
        old = [o[:] for o in self.off]
        for i in range(self.n):
            for a in (0, 1):
                beside = (old[i - 1][a] + old[(i + 1) % self.n][a]) / 2
                force = -spring * old[i][a] + 300 * (beside - old[i][a]) - damping * self.vel[i][a]
                self.vel[i][a] += force * dt
                self.off[i][a] += self.vel[i][a] * dt
            self._limit(i)

    def moving(self):
        return (max(abs(v) for pair in self.off + self.vel for v in pair) > 0.002
                or abs(self.flat_speed) > 0.002 or abs(self._press() - self.flat) > 0.002
                or abs(self.grip_speed) > 0.002 or abs(self._swell() - self.grip) > 0.002
                or (bool(self.holds) and self.held < 1.4))

    def shape(self):
        """The outline to draw: what one side loses, the free sides bulge out by."""
        pts = [self.point(i) for i in range(self.n)]
        for _ in range(2):                       # smooth away any kink
            pts = [tuple((pts[i - 1][a] + 2 * pts[i][a] + pts[(i + 1) % self.n][a]) / 4
                         for a in (0, 1)) for i in range(self.n)]
        area = abs(sum(pts[i - 1][0] * pts[i][1] - pts[i][0] * pts[i - 1][1]
                       for i in range(self.n))) / 2
        whole = self.n / 2 * math.sin(2 * math.pi / self.n)
        grow = min(1.25, max(0.9, math.sqrt(whole / max(area, 1e-6))))
        out = []
        for j, (x, y) in enumerate(pts):
            held = max((self._near(i, j) for i, _s, _d in self.holds.values()), default=0.0)
            k = 1 + (grow - 1) * (1 - held)
            out.append(self.warp(x * k, y * k))
        return out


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
