# screens/pipes_play.py - the pipe puzzles inside Little Games. Logic: core/pipes_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp

from core import pipes_core as core
from screens.play_base import Play

MODES = ("Turn", "Join")
LOOKS = ("Water", "Electric")
# empty pipe, what flows in it, background square
PAINT = {"Water": ((0.8, 0.82, 0.86), (0.2, 0.62, 0.95), (0.2, 0.22, 0.27)),
         "Electric": ((0.36, 0.38, 0.45), (1.0, 0.85, 0.2), (0.12, 0.13, 0.17))}
DOTS = ((0.95, 0.33, 0.33), (0.3, 0.6, 1.0), (0.35, 0.82, 0.4), (1.0, 0.8, 0.2),
        (0.75, 0.45, 0.95), (1.0, 0.55, 0.2), (0.3, 0.85, 0.85), (0.98, 0.5, 0.75))
# an elbow is a quarter ring round a corner: openings -> (corner x, corner y, from, to)
ELBOWS = {core.N | core.E: (1, 1, 180, 270), core.E | core.S: (1, 0, 270, 360),
          core.S | core.W: (0, 0, 0, 90), core.W | core.N: (0, 1, 90, 180)}


class PipesPlay(Play):
    mode = 0
    look = 0
    level = 1

    def fresh(self):
        if MODES[self.mode] == "Turn":
            self.puzzle = core.Turn(self.level)
        else:
            self.puzzle = core.Join(self.level)
        self._ask()
        self.draw()

    def next(self):
        if self.puzzle.solved:
            self.level += 1
        self.fresh()

    def _ask(self):
        water = LOOKS[self.look] == "Water"
        if MODES[self.mode] == "Turn":
            what = "water reaches every pipe" if water else "every lamp lights"
            self.say(f"Level {self.level}. Tap to turn pieces until {what}.")
        else:
            what = "pipe" if water else "wire"
            self.say(f"Level {self.level}. Drag a {what} between dots of one colour, no crossing.")

    def change_mode(self):
        self.mode = (self.mode + 1) % len(MODES)
        self.fresh()

    def change_look(self):
        self.look = (self.look + 1) % len(LOOKS)
        if not self.puzzle.solved:
            self._ask()
        self.draw()

    def controls(self):
        return [(f"Play: {MODES[self.mode]}", self.change_mode),
                (f"Look: {LOOKS[self.look]}", self.change_look)]

    # ----- where things are
    def cell(self):
        return min(self.width / self.puzzle.cols, self.height / self.puzzle.rows)

    def corner(self, c, r):
        """Bottom left of a square."""
        s = self.cell()
        return (self.center_x - s * self.puzzle.cols / 2 + c * s,
                self.center_y + s * self.puzzle.rows / 2 - (r + 1) * s)

    def at(self, x, y):
        s = self.cell() or 1
        left, bottom = self.corner(0, 0)
        c, r = int((x - left) // s), int((bottom + s - y) // s)
        if 0 <= c < self.puzzle.cols and 0 <= r < self.puzzle.rows:
            return c, r
        return None

    # ----- fingers
    def press(self, x, y, finger):
        cell = self.at(x, y)
        if cell is None:
            return
        if MODES[self.mode] == "Turn":
            self.puzzle.turn(*cell)
        else:
            self.puzzle.start(cell)
        self._check()

    def drag(self, x, y, finger):
        cell = self.at(x, y)
        if MODES[self.mode] == "Join" and cell is not None:
            self.puzzle.extend(cell)
            self._check()

    def lift(self, finger):
        if MODES[self.mode] == "Join":
            self.puzzle.stop()

    def _check(self):
        if self.puzzle.solved:
            self.say("All connected! Press Next.")

    # ----- drawing
    def draw(self):
        if not hasattr(self, "puzzle"):
            return
        self.canvas.clear()
        with self.canvas:
            empty, full, back = PAINT[LOOKS[self.look]]
            s = self.cell()
            for r in range(self.puzzle.rows):
                for c in range(self.puzzle.cols):
                    Color(*back, 1)
                    x, y = self.corner(c, r)
                    Rectangle(pos=(x + 1, y + 1), size=(s - 2, s - 2))
            if MODES[self.mode] == "Turn":
                self._draw_turn(s, empty, full)
            else:
                self._draw_join(s)

    def _arms(self, x, y, s, mask, half):
        """One piece, `half` being half its thickness."""
        cx, cy = x + s / 2, y + s / 2
        if mask in ELBOWS:
            a, b, start, end = ELBOWS[mask]
            Line(circle=(x + a * s, y + b * s, s / 2, start, end), width=half, cap="none")
            return
        for way, (dx, dy) in core.STEP.items():
            if mask & way:
                Line(points=[cx, cy, cx + dx * s / 2, cy - dy * s / 2], width=half, cap="none")
        Ellipse(pos=(cx - half, cy - half), size=(half * 2, half * 2))

    def _draw_turn(self, s, empty, full):
        water = LOOKS[self.look] == "Water"
        fed = self.puzzle.fed()
        half = s * (0.14 if water else 0.05)
        for r, row in enumerate(self.puzzle.grid):
            for c, mask in enumerate(row):
                x, y = self.corner(c, r)
                wet = (c, r) in fed
                Color(*(empty if water or not wet else full), 1)
                self._arms(x, y, s, mask, half)
                if water:
                    if wet:
                        Color(*full, 1)
                        self._arms(x, y, s, mask, half * 0.55)
                    Color(*empty, 1)
                    for way, (dx, dy) in core.STEP.items():     # a collar on each mouth
                        if mask & way:
                            w, h = (half * 2.5, s * 0.07) if dx == 0 else (s * 0.07, half * 2.5)
                            mx, my = x + s / 2 + dx * s * 0.465, y + s / 2 - dy * s * 0.465
                            Rectangle(pos=(mx - w / 2, my - h / 2), size=(w, h))
                cx, cy = x + s / 2, y + s / 2
                if (c, r) == self.puzzle.source:
                    Color(0.3, 0.85, 0.5, 1)
                    Rectangle(pos=(cx - s * 0.2, cy - s * 0.2), size=(s * 0.4, s * 0.4))
                elif self.puzzle.is_end(c, r):
                    if wet and not water:
                        Color(*full, 0.3)
                        Ellipse(pos=(cx - s * 0.38, cy - s * 0.38), size=(s * 0.76, s * 0.76))
                    Color(*(full if wet else empty), 1)
                    Ellipse(pos=(cx - s * 0.23, cy - s * 0.23), size=(s * 0.46, s * 0.46))

    def _draw_join(self, s):
        water = LOOKS[self.look] == "Water"
        for i, path in enumerate(self.puzzle.paths):
            if len(path) < 2:
                continue
            points = []
            for c, r in path:
                x, y = self.corner(c, r)
                points += [x + s / 2, y + s / 2]
            if not water and self.puzzle.joined(i):
                Color(*DOTS[i], 0.3)
                Line(points=points, width=s * 0.22, joint="round", cap="round")
            Color(*DOTS[i], 1)
            Line(points=points, width=s * (0.17 if water else 0.06), joint="round", cap="round")
            if water:
                Color(1, 1, 1, 0.25)
                Line(points=points, width=max(dp(1), s * 0.03), joint="round", cap="round")
        for i, pair in enumerate(self.puzzle.ends):
            for c, r in pair:
                x, y = self.corner(c, r)
                Color(*DOTS[i], 1)
                Ellipse(pos=(x + s * 0.18, y + s * 0.18), size=(s * 0.64, s * 0.64))
