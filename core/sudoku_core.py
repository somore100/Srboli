# core/sudoku_core.py - Sudoku: puzzles with exactly one answer, notes and undo (Kivy-free).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import random

LEVELS = {"Easy": 40, "Medium": 32, "Hard": 26}     # numbers given (fewer is harder)
ALL = 0x3FE                                          # bits 1..9


def peers(i):
    r, c = divmod(i, 9)
    return _PEERS[r * 9 + c]


def _peers_of(i):
    r, c = divmod(i, 9)
    box = {(r // 3 * 3 + a) * 9 + c // 3 * 3 + b for a in range(3) for b in range(3)}
    return tuple((box | {r * 9 + k for k in range(9)} | {k * 9 + c for k in range(9)}) - {i})


_PEERS = [_peers_of(i) for i in range(81)]


def solve(grid, limit=1, rng=None):
    """Up to `limit` full solutions of a grid (0 is empty)."""
    grid = list(grid)
    found = []

    def step():
        best, options = -1, None
        for i in range(81):
            if grid[i]:
                continue
            used = 0
            for p in _PEERS[i]:
                used |= 1 << grid[p]
            free = [d for d in range(1, 10) if not used >> d & 1]
            if options is None or len(free) < len(options):
                best, options = i, free
                if len(free) <= 1:
                    break
        if best < 0:
            found.append(list(grid))
            return len(found) >= limit
        if rng:
            rng.shuffle(options)
        for d in options:
            grid[best] = d
            if step():
                return True
        grid[best] = 0
        return False

    if all(not grid[i] or all(grid[p] != grid[i] for p in _PEERS[i]) for i in range(81)):
        step()
    return found


def make(level="Easy", rng=random):
    """(puzzle, solution). Numbers are taken away while the answer stays the only one."""
    solution = solve([0] * 81, 1, rng)[0]
    puzzle = list(solution)
    order = list(range(81))
    rng.shuffle(order)
    given = 81
    for i in order:
        if given <= LEVELS[level]:
            break
        kept, puzzle[i] = puzzle[i], 0
        if len(solve(puzzle, 2)) == 1:
            given -= 1
        else:
            puzzle[i] = kept
    return puzzle, solution


class Game:
    def __init__(self, level="Easy", rng=random):
        self.level = level
        self.puzzle, self.solution = make(level, rng)
        self.values = list(self.puzzle)
        self.notes = [set() for _ in range(81)]
        self.history = []

    def given(self, i):
        return bool(self.puzzle[i])

    @property
    def won(self):
        return self.values == self.solution

    def conflicts(self):
        """Cells whose number is also in their row, column or box."""
        v = self.values
        return {i for i in range(81) if v[i] and any(v[p] == v[i] for p in _PEERS[i])}

    def left(self, digit):
        return max(0, 9 - self.values.count(digit))

    def _keep(self, cells):
        self.history.append([(i, self.values[i], set(self.notes[i])) for i in cells])
        del self.history[:-200]

    def put(self, i, digit, note=False):
        """A number (or a pencil note) into a cell; the same one again takes it out."""
        if self.given(i) or self.won:
            return False
        if note:
            if self.values[i]:
                return False
            self._keep([i])
            self.notes[i] ^= {digit}
            return True
        near = [p for p in _PEERS[i] if digit in self.notes[p]]
        self._keep([i] + near)
        self.values[i] = 0 if self.values[i] == digit else digit
        self.notes[i] = set()
        if self.values[i]:
            for p in near:              # the note there can no longer be right
                self.notes[p].discard(digit)
        return True

    def erase(self, i):
        if self.given(i) or self.won or not (self.values[i] or self.notes[i]):
            return
        self._keep([i])
        self.values[i], self.notes[i] = 0, set()

    def hint(self, i=None):
        """Fill the right number into the chosen cell, or into the first wrong or empty one."""
        if i is None or self.values[i] == self.solution[i]:
            i = next((k for k in range(81) if self.values[k] != self.solution[k]), None)
        if i is None:
            return None
        if self.values[i]:
            self.erase(i)
        self.put(i, self.solution[i])
        return i

    def undo(self):
        if not self.history or self.won:
            return
        for i, value, notes in self.history.pop():
            self.values[i], self.notes[i] = value, notes

    def to_dict(self):
        return {"level": self.level, "puzzle": self.puzzle, "solution": self.solution,
                "values": self.values, "notes": [sorted(n) for n in self.notes]}

    @classmethod
    def from_dict(cls, d):
        """A saved game, or None when it cannot be read."""
        try:
            game = cls.__new__(cls)
            game.level = d["level"] if d["level"] in LEVELS else "Easy"
            for key in ("puzzle", "solution", "values"):
                cells = [int(v) for v in d[key]]
                if len(cells) != 81 or not all(0 <= v <= 9 for v in cells):
                    return None
                setattr(game, key, cells)
            game.notes = [{int(v) for v in n} for n in d["notes"]]
            game.history = []
            return game if len(game.notes) == 81 else None
        except (KeyError, TypeError, ValueError):
            return None
