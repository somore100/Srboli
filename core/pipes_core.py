# core/pipes_core.py - two pipe puzzles. "Turn": rotate tiles until everything is fed
# from the source. "Join": draw a pipe between each pair of dots. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import random

N, E, S, W = 1, 2, 4, 8
STEP = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}      # row 0 is the top
BACK = {N: S, S: N, E: W, W: E}


def turned(mask, times=1):
    """The openings after quarter turns to the right."""
    for _ in range(times % 4):
        mask = ((mask << 1) | (mask >> 3)) & 15
    return mask


class Turn:
    def __init__(self, level=1, rng=None):
        rng = rng or random.Random()
        self.level = level
        self.cols = min(4 + (level - 1) // 2, 7)
        self.rows = self.cols + 1
        self.source = (self.cols // 2, self.rows // 2)
        self.grid = self._tree(rng)
        while True:
            for row in self.grid:
                row[:] = [turned(m, rng.randrange(4)) for m in row]
            if not self.solved:
                break

    def _tree(self, rng):
        """A pipe in every square, all joined, never a four-way piece."""
        while True:
            grid = [[0] * self.cols for _ in range(self.rows)]
            seen, edges = {self.source}, []

            def offer(c, r):
                for way, (dc, dr) in STEP.items():
                    if 0 <= c + dc < self.cols and 0 <= r + dr < self.rows:
                        edges.append((c, r, way, c + dc, r + dr))

            offer(*self.source)
            while edges:
                c, r, way, x, y = edges.pop(rng.randrange(len(edges)))
                if (x, y) in seen or bin(grid[r][c]).count("1") >= 3:
                    continue
                grid[r][c] |= way
                grid[y][x] |= BACK[way]
                seen.add((x, y))
                offer(x, y)
            if len(seen) == self.cols * self.rows:
                return grid

    def turn(self, c, r):
        if not self.solved:
            self.grid[r][c] = turned(self.grid[r][c])

    def fed(self):
        """The squares that what comes out of the source reaches."""
        seen, todo = {self.source}, [self.source]
        while todo:
            c, r = todo.pop()
            for way, (dc, dr) in STEP.items():
                x, y = c + dc, r + dr
                if (self.grid[r][c] & way and 0 <= x < self.cols and 0 <= y < self.rows
                        and self.grid[y][x] & BACK[way] and (x, y) not in seen):
                    seen.add((x, y))
                    todo.append((x, y))
        return seen

    def is_end(self, c, r):
        return bin(self.grid[r][c]).count("1") == 1 and (c, r) != self.source

    @property
    def solved(self):
        # turning never changes the number of openings, so all fed means no loose ends
        return len(self.fed()) == self.cols * self.rows


class Join:
    def __init__(self, level=1, rng=None):
        rng = rng or random.Random()
        self.level = level
        self.cols = self.rows = min(5 + (level - 1) // 2, 8)
        path = self._winding(rng)
        count = self.cols                                   # pairs of dots
        lengths = [3] * count
        for _ in range(len(path) - 3 * count):
            lengths[rng.randrange(count)] += 1
        self.answer, at = [], 0
        for n in lengths:
            self.answer.append(path[at:at + n])
            at += n
        self.ends = [(p[0], p[-1]) for p in self.answer]
        self.paths = [[] for _ in self.ends]
        self.active = None

    def _winding(self, rng):
        """One path through every square, well shuffled, so there is always an answer."""
        n = self.cols
        path = [(c if r % 2 == 0 else n - 1 - c, r) for r in range(n) for c in range(n)]
        for _ in range(n * n * 30):
            if rng.random() < 0.5:
                path.reverse()
            c, r = path[-1]
            near = [(c + dc, r + dr) for dc, dr in STEP.values()
                    if 0 <= c + dc < n and 0 <= r + dr < n and (c + dc, r + dr) != path[-2]]
            i = path.index(rng.choice(near))
            path[i + 1:] = path[:i:-1]
        return path

    def dot(self, cell):
        return next((i for i, pair in enumerate(self.ends) if cell in pair), None)

    def joined(self, i):
        p = self.paths[i]
        return len(p) > 1 and {p[0], p[-1]} == set(self.ends[i])

    def start(self, cell):
        i = self.dot(cell)
        if i is not None:
            self.paths[i] = [cell]
        else:
            i = next((k for k, p in enumerate(self.paths) if cell in p), None)
            if i is not None:
                del self.paths[i][self.paths[i].index(cell) + 1:]
        self.active = i

    def extend(self, cell):
        """Draw on toward `cell`, a square at a time (a quick finger skips some)."""
        if self.active is None:
            return
        path = self.paths[self.active]
        while path and path[-1] != cell:
            (c, r), (x, y) = path[-1], cell
            if abs(x - c) >= abs(y - r):
                step = (c + (1 if x > c else -1), r)
            else:
                step = (c, r + (1 if y > r else -1))
            if step in path:
                del path[path.index(step) + 1:]
                continue
            if self.joined(self.active) or self.dot(step) not in (None, self.active):
                return
            for other in self.paths:
                if other is not path and step in other:     # drawing across cuts it
                    del other[other.index(step):]
            path.append(step)

    def stop(self):
        self.active = None

    @property
    def solved(self):
        return all(self.joined(i) for i in range(len(self.ends)))
