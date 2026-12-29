# screens/play_base.py - one little game's picture inside Little Games.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.uix.stencilview import StencilView


class Play(StencilView):
    """Subclasses draw, step and take the finger (or several, see `fingers`)."""

    fingers = 1

    def __init__(self, say, **kw):
        super().__init__(**kw)
        self.say = say
        self._touches = set()
        self.bind(pos=lambda *a: self.draw(), size=lambda *a: self.draw())
        self.fresh()

    def on_touch_down(self, touch):
        if len(self._touches) >= self.fingers or not self.collide_point(*touch.pos) \
                or getattr(touch, "is_mouse_scrolling", False):
            return False
        self._touches.add(touch.uid)
        touch.grab(self)
        self.press(*touch.pos, touch.uid)
        self.draw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self.drag(*touch.pos, touch.uid)
            self.draw()
            return True
        return False

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self._touches.discard(touch.uid)
            self.lift(touch.uid)
            self.draw()
            return True
        return False

    def press(self, x, y, finger):
        pass

    def drag(self, x, y, finger):
        pass

    def lift(self, finger):
        pass

    def tick(self, dt):
        pass

    def controls(self):
        """[(button text, what it does)] shown above the picture."""
        return []
