# screens/learn_diagram.py - draws the small diagrams a Learn item can carry
# (core/learn_core.norm_diagram checks them): flow (boxes and arrows), bars, table,
# numberline. Plain Kivy canvas, redrawn when the size changes.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.animation import Animation
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle, Triangle
from kivy.metrics import dp, sp
from kivy.properties import NumericProperty
from kivy.uix.widget import Widget

INK = (0.85, 0.87, 0.92, 1)
MUTED = (0.60, 0.62, 0.70, 1)
BOX = (0.22, 0.30, 0.45, 1)
BAR = (0.30, 0.55, 0.90, 1)
MARK = (0.95, 0.70, 0.25, 1)
FLOW_MIN_W = dp(78)          # narrower than this per box -> the flow goes top to bottom


def _tex(text, size=12, bold=False, color=INK):
    lab = CoreLabel(text=str(text), font_size=sp(size), bold=bold, color=color)
    lab.refresh()
    return lab.texture


def _fmt(v):
    return f"{v:g}" if abs(v) < 1e6 else f"{v:.3g}"


class DiagramView(Widget):
    """With "animate" the picture builds up: step() (or a tap) fades in the next part."""

    appear = NumericProperty(1.0)          # fade of the newest part

    def __init__(self, diagram, **kw):
        kw.setdefault("size_hint_y", None)
        super().__init__(**kw)
        self.d = diagram
        # parts shown so far; a table starts with its header and first row
        self.shown = (2 if diagram["kind"] == "table" else 1) if diagram.get("animate") else self.parts()
        self.bind(appear=lambda *a: self.redraw())
        self.height = self._want_height(kw.get("width") or dp(320))
        from kivy.clock import Clock
        self._trigger = Clock.create_trigger(self.redraw, 0)
        self.bind(pos=self._trigger, size=self._trigger)

    def parts(self):
        d = self.d
        return len(d.get("nodes") or d.get("values") or d.get("rows") or [1])

    def step(self):
        """Show the next part; from the full picture, start over. -> parts now shown."""
        first = 2 if self.d["kind"] == "table" else 1
        self.shown = first if self.shown >= self.parts() else self.shown + 1
        Animation.cancel_all(self, "appear")
        self.appear = 0.0
        Animation(appear=1.0, duration=0.35).start(self)
        self.redraw()
        return self.shown

    def on_touch_down(self, touch):
        if self.d.get("animate") and self.collide_point(*touch.pos):
            self.step()
            if self.on_step:
                self.on_step()
            return True
        return super().on_touch_down(touch)

    on_step = None

    def _alpha(self, i):
        """Opacity of part i: 0 not shown yet, fading while newest, else 1."""
        if i >= self.shown:
            return 0.0
        return self.appear if i == self.shown - 1 else 1.0

    def _color(self, rgba, i):
        Color(rgba[0], rgba[1], rgba[2], rgba[3] * self._alpha(i))

    def _vertical_flow(self, width=None):
        n = len(self.d["nodes"])
        return (width or self.width) / n - dp(18) < FLOW_MIN_W

    def _want_height(self, width):
        k = self.d["kind"]
        if k == "flow":
            n = len(self.d["nodes"])
            return n * dp(46) + (n - 1) * dp(14) if self._vertical_flow(width) else dp(62)
        if k == "bars":
            return dp(160)
        if k == "table":
            return len(self.d["rows"]) * dp(28) + dp(4)
        return dp(62)

    def redraw(self, *a):
        self.canvas.clear()
        if self.width < 20:
            return
        want = self._want_height(self.width)
        if abs(want - self.height) > 1:
            self.height = want            # the size binding draws again after the layout
            return
        getattr(self, "_draw_" + self.d["kind"])()

    def _text(self, tex, cx, cy):
        Rectangle(texture=tex, size=tex.size, pos=(cx - tex.width / 2, cy - tex.height / 2))

    # ---- kinds
    def _draw_flow(self):
        nodes = self.d["nodes"]
        n = len(nodes)
        with self.canvas:
            if self._vertical_flow():
                bw, bh, gap = min(self.width, dp(260)), dp(46), dp(14)
                x = self.center_x - bw / 2
                for i, t in enumerate(nodes):
                    y = self.top - (i + 1) * bh - i * gap
                    self._color(BOX, i)
                    RoundedRectangle(pos=(x, y), size=(bw, bh), radius=[dp(8)])
                    self._color((1, 1, 1, 1), i)
                    self._text(_tex(t, 13, True), x + bw / 2, y + bh / 2)
                    if i < n - 1:
                        self._color(MUTED, i + 1)
                        ax = self.center_x
                        Line(points=[ax, y, ax, y - gap + dp(4)], width=dp(1.4))
                        Triangle(points=[ax - dp(5), y - gap + dp(6), ax + dp(5), y - gap + dp(6),
                                         ax, y - gap])
            else:
                gap = dp(18)
                bw = (self.width - (n - 1) * gap) / n
                bh = self.height - dp(10)
                y = self.y + dp(5)
                for i, t in enumerate(nodes):
                    x = self.x + i * (bw + gap)
                    self._color(BOX, i)
                    RoundedRectangle(pos=(x, y), size=(bw, bh), radius=[dp(8)])
                    self._color((1, 1, 1, 1), i)
                    self._text(_tex(t, 12, True), x + bw / 2, y + bh / 2)
                    if i < n - 1:
                        self._color(MUTED, i + 1)
                        ax, ay = x + bw, y + bh / 2
                        Line(points=[ax + dp(2), ay, ax + gap - dp(6), ay], width=dp(1.4))
                        Triangle(points=[ax + gap - dp(8), ay + dp(5), ax + gap - dp(8), ay - dp(5),
                                         ax + gap - dp(1), ay])

    def _draw_bars(self):
        labels, values = self.d["labels"], self.d["values"]
        top = max(max(values), 0) or 1
        low = min(min(values), 0)
        span = (top - low) or 1
        n = len(values)
        base_y, h = self.y + dp(22), self.height - dp(42)
        zero = base_y + (0 - low) / span * h
        slot = self.width / n
        with self.canvas:
            Color(*MUTED)
            Line(points=[self.x, zero, self.right, zero], width=1)
            for i, (lab, v) in enumerate(zip(labels, values)):
                x = self.x + i * slot + slot * 0.18
                w = slot * 0.64
                y1 = base_y + (v - low) / span * h
                grow = self._alpha(i)            # a new bar grows out of the zero line
                y1 = zero + (y1 - zero) * grow
                self._color(BAR, i)
                Rectangle(pos=(x, min(zero, y1)), size=(w, abs(y1 - zero)))
                self._color((1, 1, 1, 1), i)
                self._text(_tex(_fmt(v), 11, True), x + w / 2, max(zero, y1) + dp(9))
                self._text(_tex(lab, 11, color=MUTED), x + w / 2, self.y + dp(9))

    def _draw_table(self):
        rows = self.d["rows"]
        cols = len(rows[0])
        rh, cw = dp(28), self.width / cols
        with self.canvas:
            for r, row in enumerate(rows):
                y = self.top - (r + 1) * rh
                self._color((0.24, 0.32, 0.48, 1) if r == 0 else
                            ((0.17, 0.18, 0.21, 1) if r % 2 else (0.14, 0.15, 0.18, 1)), r)
                Rectangle(pos=(self.x, y), size=(self.width, rh))
                for c, cell in enumerate(row):
                    self._color((1, 1, 1, 1), r)
                    self._text(_tex(cell, 12, r == 0), self.x + c * cw + cw / 2, y + rh / 2)
            Color(0.30, 0.32, 0.38, 1)
            Line(rectangle=(self.x, self.top - len(rows) * rh, self.width, len(rows) * rh), width=1)

    def _draw_numberline(self):
        lo, hi, marks = self.d["min"], self.d["max"], self.d["marks"]
        x0, x1 = self.x + dp(14), self.right - dp(14)
        y = self.y + dp(30)
        pos = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)
        with self.canvas:
            Color(*INK)
            Line(points=[x0, y, x1, y], width=dp(1.3))
            for v in (lo, hi):
                Line(points=[pos(v), y - dp(6), pos(v), y + dp(6)], width=dp(1.2))
                self._text(_tex(_fmt(v), 11, color=MUTED), pos(v), y - dp(16))
            step = 10 ** max(0, len(str(int(hi - lo))) - 1) if hi - lo > 12 else 1
            v = lo
            while v <= hi and hi - lo <= 60 * step:
                Line(points=[pos(v), y - dp(3), pos(v), y + dp(3)], width=1)
                v += step
            for m in marks:
                Color(*MARK)
                RoundedRectangle(pos=(pos(m) - dp(6), y - dp(6)), size=(dp(12), dp(12)),
                                 radius=[dp(6)])
                Color(1, 1, 1, 1)
                self._text(_tex(_fmt(m), 12, True, MARK), pos(m), y + dp(18))
