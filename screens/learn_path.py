# screens/learn_path.py - the lines of Learn's paths: between the lessons of a course,
# and from one course to the next.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.graphics import Color, InstructionGroup, Line
from kivy.metrics import dp
from kivy.uix.widget import Widget

WALKED, AHEAD = (0.30, 0.68, 0.42, 1), (0.34, 0.37, 0.46, 1)


class Connectors:
    """Lines drawn behind `column` from the bottom of one node to the top of the next.
    Add pairs, then they follow the nodes whenever the layout moves them."""

    def __init__(self, column):
        self.pairs = []                     # (upper node, lower node, walked already)
        self.group = InstructionGroup()
        column.canvas.before.add(self.group)
        self.redraw = Clock.create_trigger(self.draw)

    def add(self, upper, lower, walked=False):
        self.pairs.append((upper, lower, walked))
        for node in (upper, lower):
            node.bind(pos=lambda *a: self.redraw(), size=lambda *a: self.redraw())
        self.redraw()

    def draw(self, *a):
        self.group.clear()
        for upper, lower, walked in self.pairs:
            ax, ay, bx, by = upper.center_x, upper.y, lower.center_x, lower.top
            middle = (ay + by) / 2
            self.group.add(Color(*(WALKED if walked else AHEAD)))
            self.group.add(Line(bezier=[ax, ay, ax, middle, bx, middle, bx, by],
                                width=dp(2.5), segments=40))


class PathRow(Widget):
    """One step of a course: the node, a step or two to the side, with its title
    beside it, so the line between steps never runs through the words."""

    def __init__(self, node, title, col, **kw):
        kw.setdefault("height", dp(108))
        super().__init__(size_hint=(None, None), pos_hint={"center_x": 0.5}, **kw)
        self.node, self.title, self.col = node, title, col
        self.add_widget(node)
        self.add_widget(title)
        self.bind(pos=self._place, size=self._place)
        node.bind(size=self._place)
        self._place()

    def _place(self, *a):
        step = min(dp(64), self.width * 0.14)
        self.node.center_x = self.center_x + self.col * step
        self.node.center_y = self.center_y
        gap = dp(8)
        if self.col <= 0:                               # the title goes where there is room
            x, width = self.node.right + gap, self.right - self.node.right - gap
            self.title.halign = "left"
        else:
            x, width = self.x, self.node.x - gap - self.x
            self.title.halign = "right"
        self.title.pos, self.title.size = (x, self.node.y), (max(0, width), self.node.height)
        self.title.text_size = self.title.size
