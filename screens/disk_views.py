# screens/disk_views.py - the pictures of a folder for Disk Space: bars, columns and
# a map (every rectangle's area is its size). Read-only, like the screen itself.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.widget import Widget

from core import disk_usage_core as core
from core.file_inspect_core import human_size

COLOURS = {
    "folder": (0.20, 0.45, 0.75), "Pictures": (0.75, 0.25, 0.70), "Video": (0.20, 0.65, 0.30),
    "Audio": (0.85, 0.75, 0.15), "Documents": (0.25, 0.60, 0.80), "Archives": (0.85, 0.50, 0.15),
    "Code": (0.20, 0.65, 0.65), "Programs": (0.75, 0.25, 0.25), "Other": (0.55, 0.57, 0.62),
    "rest": (0.33, 0.34, 0.37),
}


def _write(text, x, y, width, height, size=11, colour=(1, 1, 1, 1), center=False):
    """Text on the current canvas inside (x, y, width, height), cut to fit."""
    if width < dp(14) or height < sp(size):
        return
    lbl = CoreLabel(text=text, font_size=sp(size), shorten=True, shorten_from="right",
                    text_size=(int(width), None))
    lbl.refresh()
    tw, th = lbl.texture.size
    Color(*colour)
    Rectangle(texture=lbl.texture, size=(tw, th),
              pos=(x + ((width - tw) / 2 if center else 0), y + (height - th) / 2))


class _Picture(Widget):
    """Draws itself again when resized; a tap on a part calls on_pick(item)."""

    def __init__(self, on_pick, **kw):
        super().__init__(**kw)
        self.on_pick = on_pick
        self.hits = []                      # ((x, y, w, h), item), topmost last
        self.bind(pos=self.redraw, size=self.redraw)

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos) or str(getattr(touch, "button", "")).startswith("scroll"):
            return super().on_touch_down(touch)
        for (x, y, w, h), item in reversed(self.hits):
            if x <= touch.x <= x + w and y <= touch.y <= y + h:
                self.on_pick(item)
                return True
        return True


class BarRow(_Picture):
    """A name, its size and a bar: the biggest entry fills the whole width."""

    def __init__(self, item, biggest, on_pick, **kw):
        super().__init__(on_pick, size_hint_y=None, height=dp(46), **kw)
        self.item, self.biggest = item, biggest or 1

    def redraw(self, *a):
        label, size, kind, _node, _path = self.item
        self.canvas.clear()
        x, w = self.x + dp(4), self.width - dp(8)
        with self.canvas:
            _write(label, x, self.y + dp(18), w - dp(92), dp(24), 12)
            _write(human_size(size), x + w - dp(88), self.y + dp(18), dp(88), dp(24), 12,
                   (0.75, 0.75, 0.75, 1))
            Color(0.14, 0.15, 0.17, 1)
            Rectangle(pos=(x, self.y + dp(8)), size=(w, dp(8)))
            Color(*COLOURS[kind], 1)
            Rectangle(pos=(x, self.y + dp(8)), size=(max(dp(2), w * size / self.biggest), dp(8)))
        self.hits = [((self.x, self.y, self.width, self.height), self.item)]


class Columns(_Picture):
    """The biggest entries side by side, with a scale on the left."""

    def __init__(self, items, on_pick, **kw):
        super().__init__(on_pick, **kw)
        self.items = items

    def redraw(self, *a):
        self.canvas.clear()
        self.hits = []
        if not self.items or self.width < dp(100) or self.height < dp(80):
            return
        # as many columns as can carry a readable name; the rest are in Bars
        shown = self.items[:max(3, min(12, int((self.width - dp(56)) // dp(58))))]
        top = shown[0][1] or 1
        left, bottom = self.x + dp(56), self.y + dp(40)
        width, height = self.width - dp(60), self.height - dp(62)
        step = width / len(shown)
        with self.canvas:
            for i in range(5):
                y = bottom + height * i / 4
                Color(0.3, 0.3, 0.33, 1)
                Line(points=[left, y, left + width, y], width=1)
                _write(human_size(top * i // 4), self.x, y - dp(8), dp(54), dp(16), 10,
                       (0.65, 0.65, 0.65, 1))
            for i, item in enumerate(shown):
                label, size, kind, _node, _path = item
                x, w = left + step * i + step * 0.12, step * 0.76
                h = max(dp(2), height * size / top)
                Color(*COLOURS[kind], 1)
                Rectangle(pos=(x, bottom), size=(w, h))
                _write(human_size(size), x - step * 0.1, bottom + h + dp(2), w + step * 0.2,
                       dp(16), 10, center=True)
                _write(label, left + step * i, self.y + dp(20), step - dp(2), dp(18), 10,
                       center=True)
                self.hits.append(((left + step * i, self.y, step, self.height), item))


class TreeMap(_Picture):
    """Folders hold their contents as smaller rectangles; files take their kind's colour."""

    def __init__(self, node, on_pick, **kw):
        super().__init__(on_pick, **kw)
        self.node = node

    def redraw(self, *a):
        self.canvas.clear()
        self.hits = []
        if self.width < dp(60) or self.height < dp(60):
            return
        rects = core.map_rects(self.node, self.x, self.y, self.width, self.height,
                               head=dp(16), smallest=dp(5))
        with self.canvas:
            for (x, y, w, h), item, inside in rects:
                label, size, kind, _node, _path = item
                shade = 0.55 if inside else 1
                r, g, b = COLOURS[kind]
                Color(r * shade, g * shade, b * shade, 1)
                Rectangle(pos=(x + 1, y + 1), size=(max(0, w - 2), max(0, h - 2)))
                if w > dp(48) and h > dp(16):
                    if inside:                  # a folder: its name is the header strip
                        _write(f"{label}  {human_size(size)}", x + dp(3), y + h - dp(16),
                               w - dp(6), dp(16), 10)
                    elif h > dp(34):
                        _write(label, x + dp(3), y + h / 2, w - dp(6), dp(15), 10, center=True)
                        _write(human_size(size), x + dp(3), y + h / 2 - dp(15), w - dp(6),
                               dp(15), 10, center=True)
                    else:
                        _write(label, x + dp(3), y, w - dp(6), h, 10, center=True)
                self.hits.append(((x, y, w, h), item))
