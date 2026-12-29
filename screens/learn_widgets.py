# screens/learn_widgets.py - interactive parts of a Learn lesson: tap-to-open cards,
# a diagram that builds up step by step, and a graph with a slider. The data is checked in
# core/learn_core.py (norm_reveal, norm_diagram, norm_slider).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.animation import Animation
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

from core import learn_core as L
from core import math_steps_core as ms
from screens.learn_diagram import DiagramView

CARD = (0.22, 0.30, 0.45, 1)


def _fit_column(box):
    box.bind(minimum_height=box.setter("height"))


def _text(text, size=14, color=(0.9, 0.92, 0.96, 1), pad=(dp(12), dp(8))):
    lab = Label(text=text, font_size=sp(size), color=color, size_hint_y=None, padding=pad,
                halign="left", valign="top")
    lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1]))
    return lab


class RevealCards(BoxLayout):
    """Each card is a button; tapping fades its text in underneath (tap again to close)."""

    def __init__(self, cards, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6), **kw)
        _fit_column(self)
        self.buttons, self.opened = [], set()
        self._slots = []
        for i, c in enumerate(cards):
            part = BoxLayout(orientation="vertical", size_hint_y=None)
            _fit_column(part)
            b = Button(text=f"+  {c['label']}", size_hint_y=None, height=dp(44), font_size=sp(13),
                       background_normal="", background_color=CARD, halign="left",
                       valign="middle")
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(24), v[1])))
            b.bind(on_release=lambda inst, i=i: self.toggle(i))
            part.add_widget(b)
            self.add_widget(part)
            self.buttons.append(b)
            self._slots.append((part, c, None))

    def toggle(self, i):
        part, card, body = self._slots[i]
        if body is None:
            body = _text(card["text"])
            body.opacity = 0
            part.add_widget(body)
            Animation(opacity=1, duration=0.3).start(body)
            self.opened.add(i)
        else:
            part.remove_widget(body)
            body = None
        self.buttons[i].text = f"{'-' if body else '+'}  {card['label']}"
        self._slots[i] = (part, card, body)


class SteppedDiagram(BoxLayout):
    """The diagram plus a "Show next" button."""

    def __init__(self, diagram, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(4), **kw)
        _fit_column(self)
        self.view = DiagramView(diagram)
        self.view.on_step = self._label
        self.add_widget(self.view)
        self.btn = Button(size_hint_y=None, height=dp(38), font_size=sp(12))
        self.btn.bind(on_release=lambda *a: (self.view.step(), self._label()))
        self.add_widget(self.btn)
        self._label()

    def _label(self):
        v = self.view
        self.btn.text = ("Start over" if v.shown >= v.parts()
                         else f"Show next  ({v.shown} of {v.parts()})")


def _fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".") or "0"


class GraphView(Widget):
    """y = expr over d['x'], for one value of the adjustable letter. The y range is fixed
    from the whole slider range, so the curve visibly moves instead of the axis."""

    SAMPLES = 120

    def __init__(self, d, **kw):
        super().__init__(size_hint_y=None, height=dp(190), **kw)
        self.d = d
        self.node = ms.parse_expr(d["expr"])
        self.value = d["start"]
        ys = []
        for k in range(9):
            a = d["min"] + (d["max"] - d["min"]) * k / 8.0
            ys += [y for _x, y in self.points(a) if y is not None]
        ys.sort()
        if ys:                                   # ignore the wildest 5% (1/x near 0)
            cut = len(ys) // 20
            lo, hi = ys[cut], ys[-1 - cut]
        else:
            lo, hi = -1.0, 1.0
        lo, hi = min(lo, 0.0), max(hi, 0.0)
        if hi - lo < 1e-9:
            lo, hi = lo - 1, hi + 1
        self.y_range = (lo, hi)
        self.bind(pos=self.redraw, size=self.redraw)

    def points(self, a):
        x0, x1 = self.d["x"]
        out = []
        for k in range(self.SAMPLES + 1):
            x = x0 + (x1 - x0) * k / float(self.SAMPLES)
            out.append((x, L.eval_graph(self.node, {"x": x, self.d["var"]: a})))
        return out

    def set_value(self, a):
        self.value = a
        self.redraw()

    def redraw(self, *a):
        self.canvas.clear()
        if self.width < 20:
            return
        x0, x1 = self.d["x"]
        lo, hi = self.y_range
        px = lambda x: self.x + (x - x0) / (x1 - x0) * self.width
        py = lambda y: self.y + (y - lo) / (hi - lo) * self.height
        with self.canvas:
            Color(0.13, 0.14, 0.18, 1)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(8)])
            Color(0.45, 0.47, 0.55, 1)
            if x0 <= 0 <= x1:
                Line(points=[px(0), self.y, px(0), self.y + self.height], width=1)
            # x + width, not self.right: that alias can still be the old value inside a size callback
            Line(points=[self.x, py(0), self.x + self.width, py(0)], width=1)
            Color(0.40, 0.70, 1.0, 1)
            run = []
            for x, y in self.points(self.value) + [(0, None)]:
                if y is None or not lo - (hi - lo) * 0.02 <= y <= hi + (hi - lo) * 0.02:
                    if len(run) >= 4:
                        Line(points=run, width=dp(1.4))
                    run = []
                else:
                    run += [px(x), py(y)]


class SliderGraph(BoxLayout):
    def __init__(self, d, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(2), **kw)
        _fit_column(self)
        self.d = d
        self.formula = _text("", 14, pad=(0, dp(2)))
        self.graph = GraphView(d)
        self.slider = Slider(min=d["min"], max=d["max"], value=d["start"], size_hint_y=None,
                             height=dp(40))
        self.slider.bind(value=lambda w, v: self._changed(v))
        for w in (self.formula, self.graph, self.slider,
                  _text(f"x from {_fmt(d['x'][0])} to {_fmt(d['x'][1])}.  Drag to change "
                        f"{d['var']}.", 11, (0.62, 0.66, 0.75, 1), (0, 0))):
            self.add_widget(w)
        self._changed(d["start"])

    def _changed(self, v):
        self.graph.set_value(round(v, 2))
        self.formula.text = f"y = {self.d['expr']}      {self.d['var']} = {_fmt(round(v, 2))}"
