# screens/untangle_screen.py - "Untangle": a messy loop or net; move its points (or pull the
# rope) until no line crosses another. Red lines still cross; green means untangled. The
# board stays movable after that, and "Watch" shows it being solved.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import time

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget

import app_data
from core import theme
from core import untangle_core as core
from core.jsonio import read_json, write_json_atomic
from screens.scaffold import ToolScreen

RED, GREEN, BLUE, DOT = (0.93, 0.36, 0.36), (0.3, 0.8, 0.48), (0.45, 0.65, 1.0), (0.93, 0.95, 1.0)
HELD = (0.85, 0.8, 0.2)
GOLD = (1.0, 0.85, 0.15)
STEP = 0.35                     # seconds "Watch" spends on each point


def _best_path():
    import os
    return os.path.join(app_data.subdir("untangle"), "best.json")


class Board(Widget):
    """The square-free playing field: points are kept in 0..1 of its size."""

    def __init__(self, on_change, **kw):
        super().__init__(**kw)
        self.on_change = on_change
        self.mode = "points"
        self.points, self.lines, self.solution = [], [], []
        self.watched, self._watch_ev = False, None
        self.undo = []
        self.moves = 0
        self.solved = False
        self.bad, self.count = set(), 0
        self._weights, self._last, self._touch = None, None, None
        self.bind(pos=self.redraw, size=self.redraw)

    def load(self, points, lines=None, solution=None):
        """lines None = a closed loop."""
        self.stop_watching()
        self.loop = lines is None
        self.points = list(points)
        self.lines = core.ring(len(points)) if lines is None else list(lines)
        self.solution = solution
        self.watched = False
        self.undo, self.moves, self.solved = [], 0, False
        self._weights = self._touch = None
        self._judge()
        self.redraw()

    # ----- watching it being solved -----
    @property
    def watching(self):
        return self._watch_ev is not None

    def watch(self):
        """Move the points to a solution one at a time. Call again to stop."""
        if self.watching:
            self.stop_watching()
            self.redraw()
            return
        if self._touch is not None:
            return
        self.watched = True
        if self.loop:                                   # round on the board as it is now
            self.solution = core.circle_for(self.points, self.size)
        self.undo = (self.undo + [list(self.points)])[-60:]
        self._todo = [i for i, p in enumerate(self.points) if p != self.solution[i]]
        self._from, self._t = None, 0.0
        self._watch_ev = Clock.schedule_interval(self.watch_step, 1 / 30)
        self.on_change()

    def watch_step(self, dt):
        if not self._todo:
            self.stop_watching()
            self.solved = self.count == 0
            self.redraw()
            self.on_change()
            return False
        i = self._todo[0]
        if self._from is None:
            self._from, self._t = self.points[i], 0.0
        self._t = min(1.0, self._t + dt / STEP)
        s = self._t * self._t * (3 - 2 * self._t)            # ease in and out
        a, b = self._from, self.solution[i]
        self.points[i] = b if self._t >= 1 else (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
        self._weights = {i: 1.0}
        if self._t >= 1:
            self._todo.pop(0)
            self._from = None
        self._judge()
        self.redraw()
        self.on_change()
        return True

    def stop_watching(self):
        if self._watch_ev is not None:
            self._watch_ev.cancel()
            self._watch_ev = self._weights = None

    def take_back(self):
        self.stop_watching()
        if self.undo and self._touch is None:
            self.points = self.undo.pop()
            self.moves = max(0, self.moves - 1)
            self.solved = False
            self._judge()
            self.redraw()
            self.on_change()

    def even(self):
        """Loop only: the points that are already placed like part of a circle."""
        return core.even_points(self.points, self.size) if self.loop and self.points else set()

    # ----- drawing -----
    def _px(self, p):
        return self.x + p[0] * self.width, self.y + p[1] * self.height

    def _judge(self):
        self.bad, self.count = core.crossings(self.points, self.lines) if self.points else (set(), 0)

    def redraw(self, *a):
        self.canvas.clear()
        n = len(self.points)
        with self.canvas:
            Color(*theme.SURFACE[:3], 1)
            Rectangle(pos=self.pos, size=self.size)
            held = self._weights or {}
            main = max(held, key=held.get) if held else None
            for i, (a, b) in enumerate(self.lines):
                Color(*(RED if i in self.bad else HELD if main in (a, b) else GREEN if not self.count else BLUE), 1)
                Line(points=[*self._px(self.points[a]), *self._px(self.points[b])], width=dp(1.6),
                     cap="round")
            r = dp(9) if n <= 22 else dp(7)
            even = self.even()
            for i, p in enumerate(self.points):
                x, y = self._px(p)
                Color(*(GOLD if i in even else GREEN if not self.count else DOT), 1)
                Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
                if held.get(i, 0) > 0.05:
                    Color(1, 0.8, 0.3, held[i])
                    Line(circle=(x, y, r + dp(4)), width=dp(1.5))

    # ----- touch -----
    def _unit(self, pos):
        return ((pos[0] - self.x) / max(1.0, self.width), (pos[1] - self.y) / max(1.0, self.height))

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos) or self._touch is not None or not self.points:
            return False
        if self.watching:                                    # touching the board takes over
            self.stop_watching()
            self.redraw()
            self.on_change()
        p, scale = self._unit(touch.pos), (self.width, self.height)
        if self.mode == "points":
            i = core.nearest_point(self.points, p, dp(34), scale)
            weights = None if i is None else {i: 1.0}
        else:
            place = core.nearest_place(self.points, p, dp(60), scale, self.lines)
            weights = None if place is None else core.pull_weights(
                len(self.points), *place, edges=None if self.loop else self.lines)
        if weights is None:
            return False
        self._weights, self._last, self._touch = weights, p, touch.uid
        self._before = list(self.points)
        touch.grab(self)
        self.redraw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self or touch.uid != self._touch:
            return False
        p = self._unit(touch.pos)
        self.points = core.moved(self.points, self._weights, p[0] - self._last[0], p[1] - self._last[1])
        self._last = p
        self._judge()
        self.redraw()
        self.on_change()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self or touch.uid != self._touch:
            return False
        touch.ungrab(self)
        self._weights = self._touch = None
        if self.points != self._before:
            self.undo = (self.undo + [self._before])[-60:]
            self.moves += 1
        self.solved = self.count == 0 and self.moves > 0
        self.redraw()
        self.on_change()
        return True


class UntangleScreen(ToolScreen):
    title = "Untangle"
    KINDS = {"Loop": core.LEVELS, "Net": core.NET_LEVELS}

    def __init__(self, **kw):
        super().__init__(**kw)
        self.level = core.LEVELS[0][0]
        self._start, self._seconds, self._result = None, 0.0, None
        self._tick_ev = None
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.kind_sp = Spinner(text="Loop", values=list(self.KINDS), font_size=sp(13), size_hint_x=0.6)
        self.kind_sp.bind(text=lambda w, v: self.new())
        self.level_sp = Spinner(text=self.level, values=[n for n, _ in core.LEVELS], font_size=sp(13),
                                size_hint_x=0.6)
        self.level_sp.bind(text=lambda w, v: self.new(v))
        self.mode_btn = Button(font_size=sp(13))
        self.mode_btn.bind(on_release=lambda *a: self.flip_mode())
        for w in (self.kind_sp, self.level_sp, self.mode_btn):
            row.add_widget(w)
        self.body.add_widget(row)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        for text, fn in (("New", self.new), ("Undo", lambda: self.board.take_back()),
                         ("Watch it solve", lambda: self.board.watch())):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda w, fn=fn: fn())
            row.add_widget(b)
        self.watch_btn = b
        self.body.add_widget(row)
        self.status = Label(font_size=sp(13), size_hint_y=None, height=dp(34), halign="center",
                            valign="middle")
        self.status.bind(size=lambda w, s: setattr(w, "text_size", s))
        self.body.add_widget(self.status)
        self.board = Board(self.changed)
        self.body.add_widget(self.board)
        self._set_mode("points")
        self.new()

    def _set_mode(self, mode):
        self.board.mode = mode
        self.mode_btn.text = "Grab: points" if mode == "points" else "Grab: pull the rope"

    def flip_mode(self):
        self._set_mode("pull" if self.board.mode == "points" else "points")

    def new(self, level=None):
        if level and level != self.level_sp.text:
            self.level_sp.text = level                  # which calls new() again
            return
        self.level = level or self.level
        n = dict(self.KINDS[self.kind_sp.text])[self.level]
        self._start, self._seconds, self._result = None, 0.0, None
        if self.kind_sp.text == "Loop":
            self.board.load(core.new_game(n))
        else:
            self.board.load(*core.new_net(n))
        self.changed()

    def _key(self):
        return self.level if self.board.loop else "net " + self.level

    def best(self):
        return read_json(_best_path(), {}) or {}

    def changed(self):
        b = self.board
        self.watch_btn.text = "Stop" if b.watching else "Watch it solve"
        if self._start is None and b.moves + (b._touch is not None):
            self._start = time.monotonic()
        if self._start is not None and self._result is None and not b.watched:
            self._seconds = time.monotonic() - self._start
        if b.solved:
            self._solved()
            return
        best = self.best().get(self._key())
        self.status.color = (0.9, 0.9, 0.9, 1)
        self.status.text = (f"Crossings: {b.count}    Moves: {b.moves}"
                            + ("" if b.watched else f"    {self._seconds:.0f} s")
                            + (f"    Best: {best:.0f} s" if best else ""))

    def _solved(self):
        """The first time it turns green is the result; the board can still be moved."""
        b = self.board
        if self._result is None and not b.watched:
            best = self.best()
            old = best.get(self._key())
            note = ""
            if old is None or self._seconds < old:
                best[self._key()] = round(self._seconds, 1)
                write_json_atomic(_best_path(), best)
                note = "  New best!"
            self._result = f"Untangled in {self._seconds:.0f} s, {b.moves} moves.{note}"
        text = "Solved for you. Press New for your own go." if b.watched else self._result
        if b.loop:
            even, n = len(b.even()), len(b.points)
            text += (f"\nRoundness {core.roundness(b.points, b.size)}%.  "
                     + ("A perfect circle!" if even == n else f"Yellow points: {even}/{n}"))
        self.status.color = (*GREEN, 1)
        self.status.text = text

    def on_enter(self, *a):
        self._tick_ev = Clock.schedule_interval(lambda dt: self._result or self._start is None
                                                or self.changed(), 1.0)

    def on_leave(self, *a):
        self.board.stop_watching()
        if self._tick_ev:
            self._tick_ev.cancel()
            self._tick_ev = None
