# screens/untangle_screen.py - "Untangle": a messy closed loop; move its points (or pull the
# rope) until no line crosses another. Red lines still cross; green means untangled.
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


def _best_path():
    import os
    return os.path.join(app_data.subdir("untangle"), "best.json")


class Board(Widget):
    """The square-free playing field: points are kept in 0..1 of its size."""

    def __init__(self, on_change, **kw):
        super().__init__(**kw)
        self.on_change = on_change
        self.mode = "points"
        self.points = []
        self.undo = []
        self.moves = 0
        self.solved = False
        self.bad, self.count = set(), 0
        self._weights, self._last, self._touch = None, None, None
        self.bind(pos=self.redraw, size=self.redraw)

    def load(self, points):
        self.points = list(points)
        self.undo, self.moves, self.solved = [], 0, False
        self._weights = self._touch = None
        self._judge()
        self.redraw()

    def take_back(self):
        if self.undo and self._touch is None:
            self.points = self.undo.pop()
            self.moves = max(0, self.moves - 1)
            self.solved = False
            self._judge()
            self.redraw()
            self.on_change()

    # ----- drawing -----
    def _px(self, p):
        return self.x + p[0] * self.width, self.y + p[1] * self.height

    def _judge(self):
        self.bad, self.count = core.crossings(self.points) if self.points else (set(), 0)

    def redraw(self, *a):
        self.canvas.clear()
        n = len(self.points)
        with self.canvas:
            Color(*theme.SURFACE[:3], 1)
            Rectangle(pos=self.pos, size=self.size)
            for i in range(n):
                Color(*(GREEN if not self.count else RED if i in self.bad else BLUE), 1)
                Line(points=[*self._px(self.points[i]), *self._px(self.points[(i + 1) % n])], width=dp(1.6),
                     cap="round")
            r = dp(9) if n <= 22 else dp(7)
            held = self._weights or {}
            for i, p in enumerate(self.points):
                x, y = self._px(p)
                Color(*(GREEN if not self.count else DOT), 1)
                Ellipse(pos=(x - r, y - r), size=(2 * r, 2 * r))
                if held.get(i, 0) > 0.05:
                    Color(1, 0.8, 0.3, held[i])
                    Line(circle=(x, y, r + dp(4)), width=dp(1.5))

    # ----- touch -----
    def _unit(self, pos):
        return ((pos[0] - self.x) / max(1.0, self.width), (pos[1] - self.y) / max(1.0, self.height))

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos) or self._touch is not None or not self.points or self.solved:
            return False
        p, scale = self._unit(touch.pos), (self.width, self.height)
        if self.mode == "points":
            i = core.nearest_point(self.points, p, dp(34), scale)
            weights = None if i is None else {i: 1.0}
        else:
            place = core.nearest_place(self.points, p, dp(60), scale)
            weights = None if place is None else core.pull_weights(len(self.points), *place)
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

    def __init__(self, **kw):
        super().__init__(**kw)
        self.level = core.LEVELS[0][0]
        self._start = None
        self._seconds = 0.0
        self._tick_ev = None
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self.level_sp = Spinner(text=self.level, values=[n for n, _ in core.LEVELS], font_size=sp(13))
        self.level_sp.bind(text=lambda w, v: self.new(v))
        self.mode_btn = Button(font_size=sp(13))
        self.mode_btn.bind(on_release=lambda *a: self.flip_mode())
        for text, fn in (("New", self.new), ("Undo", lambda: self.board.take_back())):
            b = Button(text=text, font_size=sp(13), size_hint_x=0.6)
            b.bind(on_release=lambda w, fn=fn: fn())
            row.add_widget(b)
        row.add_widget(self.mode_btn)
        row.add_widget(self.level_sp)
        self.body.add_widget(row)
        self.status = Label(font_size=sp(13), size_hint_y=None, height=dp(26))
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
        self.board.load(core.new_game(dict(core.LEVELS)[self.level]))
        self._start, self._seconds = None, 0.0
        self.changed()

    def best(self):
        return read_json(_best_path(), {}) or {}

    def changed(self):
        b = self.board
        if self._start is None and b.moves + (b._touch is not None):
            self._start = time.monotonic()
        if self._start is not None and not b.solved:
            self._seconds = time.monotonic() - self._start
        if b.solved:
            self._solved()
            return
        best = self.best().get(self.level)
        self.status.color = (0.9, 0.9, 0.9, 1)
        self.status.text = (f"Crossings: {b.count}    Moves: {b.moves}    {self._seconds:.0f} s"
                            + (f"    Best: {best:.0f} s" if best else ""))

    def _solved(self):
        best = self.best()
        old = best.get(self.level)
        note = ""
        if old is None or self._seconds < old:
            best[self.level] = round(self._seconds, 1)
            write_json_atomic(_best_path(), best)
            note = "  New best!"
        round_ = core.roundness(self.board.points)
        ring = "  A real circle!" if round_ >= 85 else ""
        self.status.color = (*GREEN, 1)
        self.status.text = (f"Untangled in {self._seconds:.0f} s, {self.board.moves} moves. "
                            f"Roundness {round_}%.{ring}{note}")

    def on_enter(self, *a):
        self._tick_ev = Clock.schedule_interval(lambda dt: self.board.solved or self._start is None
                                                or self.changed(), 1.0)

    def on_leave(self, *a):
        if self._tick_ev:
            self._tick_ev.cancel()
            self._tick_ev = None
