# screens/learn_map.py - a course drawn as connected ideas: each lesson is a
# node, lines run from a lesson to the ones it unlocks. Layout and unlock rules
# are in core/learn_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

from kivy.graphics import Color, InstructionGroup, Line
from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.relativelayout import RelativeLayout

from core import learn_core as L

NODE_W, NODE_H = dp(118), dp(62)
GAP_X, GAP_Y = dp(12), dp(46)
CATEGORY = [(0.36, 0.62, 0.95), (0.95, 0.66, 0.30), (0.66, 0.52, 0.93),
            (0.35, 0.76, 0.55), (0.93, 0.45, 0.55), (0.45, 0.75, 0.80)]
FILL = {"done": (0.16, 0.45, 0.25, 1), "current": (0.20, 0.40, 0.70, 1),
        "open": (0.22, 0.24, 0.30, 1), "locked": (0.13, 0.14, 0.17, 1)}


class KnowledgeMap(RelativeLayout):
    """Put it in a ScrollView that scrolls both ways and call fit() with its width."""

    def __init__(self, plan, st, on_tap, **kw):
        super().__init__(size_hint=(None, None), **kw)
        self.layout = L.map_layout(plan)
        self.buttons, self.states = [], []
        # its own group: canvas.before also holds what RelativeLayout needs
        self._lines = InstructionGroup()
        self.canvas.before.add(self._lines)
        for n in self.layout["nodes"]:
            state = L.lesson_state(st, plan, n["ui"], n["li"])
            category = plan["units"][n["ui"]]["title"]
            mark = {"done": "Done", "locked": "Locked"}.get(state, "Start")
            b = Button(text=f"{n['title']}\n{category} - {mark}", font_size=sp(11),
                       size_hint=(None, None), size=(NODE_W, NODE_H), halign="center",
                       valign="middle", max_lines=3, shorten=False,
                       text_size=(NODE_W - dp(10), NODE_H - dp(6)),
                       background_normal="", background_color=FILL[state],
                       color=(0.55, 0.57, 0.62, 1) if state == "locked" else (1, 1, 1, 1))
            b.bind(on_release=lambda i, n=n: on_tap(n["ui"], n["li"]))
            self.buttons.append(b)
            self.states.append(state)
            self.add_widget(b)
        self.fit(0)

    def fit(self, view_width):
        """Size the map and place the nodes; a narrow map sits in the middle."""
        cols, rows = self.layout["columns"], self.layout["rows"]
        needed = cols * (NODE_W + GAP_X) + GAP_X
        self.width = max(needed, view_width)
        self.height = rows * (NODE_H + GAP_Y)
        left = (self.width - needed) / 2 + GAP_X
        for b, n in zip(self.buttons, self.layout["nodes"]):
            b.pos = (left + n["x"] * (NODE_W + GAP_X),
                     self.height - GAP_Y / 2 - NODE_H - n["row"] * (NODE_H + GAP_Y))
        self._draw()

    def _draw(self):
        self._lines.clear()
        add = self._lines.add
        nodes = self.layout["nodes"]
        for a, b in self.layout["edges"]:
            start, end = self.buttons[a], self.buttons[b]
            lit = self.states[a] == "done"
            add(Color(*((0.45, 0.85, 0.55, 1) if lit else (0.35, 0.38, 0.45, 1))))
            x1, y1 = start.x + NODE_W / 2, start.y
            x2, y2 = end.x + NODE_W / 2, end.y + NODE_H
            add(Line(bezier=(x1, y1, x1, y1 - GAP_Y * 0.8, x2, y2 + GAP_Y * 0.8, x2, y2),
                     width=dp(1.6) if lit else dp(1.1)))
        for node, button in zip(nodes, self.buttons):
            # a coloured frame says which category the lesson is in
            add(Color(*CATEGORY[node["ui"] % len(CATEGORY)], 1))
            add(Line(rounded_rectangle=(button.x - dp(2), button.y - dp(2),
                                        NODE_W + dp(4), NODE_H + dp(4), dp(10)),
                     width=dp(1.3)))
