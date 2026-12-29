# core/scroll_input.py - a big text box you can scroll on a phone without the keyboard
# jumping up: while it is not being typed in, a drag scrolls and only a tap starts typing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.metrics import dp
from kivy.uix.textinput import TextInput
from kivy.utils import platform

SLOP = dp(12)


def line_step(box):
    return box.line_height + box.line_spacing


def max_scroll(box):
    lines = len(getattr(box, "_lines", ()) or ())
    return max(0, lines * line_step(box) + box.padding[1] + box.padding[3] - box.height)


def show_cursor(box):
    """Scroll so the line being typed is inside the box (after the keyboard shrank it)."""
    step, room = line_step(box), box.height - box.padding[1] - box.padding[3]
    top = box.cursor_row * step
    if top < box.scroll_y:
        box.scroll_y = top
    elif top + step > box.scroll_y + room:
        box.scroll_y = max(0, top + step - room)
    else:
        return
    box._trigger_update_graphics()


class ScrollInput(TextInput):
    touch_only = platform in ("android", "ios")

    def on_touch_down(self, touch):
        if (self.touch_only and not self.focus and not self.disabled
                and self.collide_point(*touch.pos)):
            touch.grab(self)
            touch.ud[("scroll", self.uid)] = [touch.y, touch.pos, False]
            return True
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        state = touch.ud.get(("scroll", self.uid))
        if state is None:
            return super().on_touch_move(touch)
        if touch.grab_current is self:
            if abs(touch.x - state[1][0]) + abs(touch.y - state[1][1]) > SLOP:
                state[2] = True
            if state[2]:
                self.scroll_y = max(0, min(max_scroll(self), self.scroll_y + touch.y - state[0]))
                self._trigger_update_graphics()
            state[0] = touch.y
        return True

    def on_touch_up(self, touch):
        state = touch.ud.get(("scroll", self.uid))
        if state is None:
            return super().on_touch_up(touch)
        if touch.grab_current is self:
            touch.ungrab(self)
            del touch.ud[("scroll", self.uid)]
            if not state[2]:                    # a tap: now type, where it was tapped
                self.cursor = self.get_cursor_from_xy(*touch.pos)
                self.focus = True
        return True
