# core/sliders.py - every slider in the app: a thin bar, filled up to the value, with a
# narrow marker that shows exactly where you are; the value in a bubble while dragging; and
# fine control, like a video player: drag the finger up, away from the bar, to move slowly.
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.uix.slider import Slider

FINE = ((dp(140), 0.04), (dp(48), 0.2))      # finger this far from the bar: move this much

KV = """
#:import T core.theme
<-Slider>:
    canvas:
        Color:
            rgba: (T.TEXT[0], T.TEXT[1], T.TEXT[2], 0.22)
        RoundedRectangle:
            pos: self.x + self.padding, self.center_y - dp(3)
            size: max(0, self.width - 2 * self.padding), dp(6)
            radius: [dp(3)]
        Color:
            rgba: T.ACCENT[:3] + (0.45 if self.disabled else 1,)
        RoundedRectangle:
            pos: self.x + self.padding, self.center_y - dp(3)
            size: max(0, self.width - 2 * self.padding) * self.value_normalized, dp(6)
            radius: [dp(3)]
        Color:
            rgba: (T.TEXT[0], T.TEXT[1], T.TEXT[2], 0.45 if self.disabled else 1)
        RoundedRectangle:
            pos: self.x + self.padding + (self.width - 2 * self.padding) * self.value_normalized - dp(2.5), self.center_y - dp(11)
            size: dp(5), dp(22)
            radius: [dp(2.5)]
"""


def clock(seconds):
    s = max(0, int(seconds))
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02d}:{s % 60:02d}" if h else f"{m}:{s % 60:02d}"


def bubble_text(slider):
    """What the bubble says. A screen can set slider.bubble = lambda value: text."""
    own = getattr(slider, "bubble", None)
    if own:
        return own(slider.value)
    if slider.min == 0 and slider.max == 1:
        return f"{slider.value * 100:.0f}%"
    if slider.step >= 1 or slider.max - slider.min > 20:
        return f"{slider.value:.0f}"
    return f"{slider.value:.2f}"


def fine_factor(distance):
    return next((factor for far, factor in FINE if distance > far), 1.0)


def fine_value(slider, raw, dx, factor):
    """(new unrounded value, value to show) after moving `dx` pixels in fine control."""
    room = max(1.0, slider.width - 2 * slider.padding)
    low, high = sorted((slider.min, slider.max))
    raw = max(low, min(high, raw + dx / room * (slider.max - slider.min) * factor))
    if not slider.step:
        return raw, raw
    return raw, max(low, min(high, slider.min + round((raw - slider.min) / slider.step) * slider.step))


def _hide(slider):
    slider.canvas.after.remove_group("bubble")


def _show(slider, fine):
    _hide(slider)
    label = CoreLabel(text=bubble_text(slider) + ("  fine" if fine else ""), font_size=sp(13),
                      color=(1, 1, 1, 1))
    label.refresh()
    w, h = label.texture.size
    w_box, h_box = w + dp(14), h + dp(8)
    marker = slider.x + slider.padding + (slider.width - 2 * slider.padding) * slider.value_normalized
    x = max(slider.x, min(slider.right - w_box, marker - w_box / 2))
    y = slider.center_y + dp(20)
    with slider.canvas.after:
        Color(0, 0, 0, 0.82, group="bubble")
        RoundedRectangle(pos=(x, y), size=(w_box, h_box), radius=[dp(7)], group="bubble")
        Color(1, 1, 1, 1, group="bubble")
        Rectangle(texture=label.texture, pos=(x + dp(7), y + dp(4)), size=(w, h), group="bubble")


_installed = False


def install():
    global _installed
    if _installed:
        return
    _installed = True
    Builder.load_string(KV)
    down, move, up = Slider.on_touch_down, Slider.on_touch_move, Slider.on_touch_up

    def on_touch_down(self, touch):
        used = down(self, touch)
        if used and touch.grab_current is not self and self.collide_point(*touch.pos) \
                and not self.disabled:
            touch.ud[("slider", self.uid)] = [touch.x, self.value]
            _show(self, False)
        return used

    def on_touch_move(self, touch):
        state = touch.ud.get(("slider", self.uid))
        if touch.grab_current is not self or state is None:
            return move(self, touch)
        factor = fine_factor(abs(touch.y - self.center_y))
        if factor < 1:
            state[1], self.value = fine_value(self, state[1], touch.x - state[0], factor)
            used = True
        else:
            used = move(self, touch)
            state[1] = self.value
        state[0] = touch.x
        _show(self, factor < 1)
        return used

    def on_touch_up(self, touch):
        state = touch.ud.get(("slider", self.uid))
        if touch.grab_current is self and state is not None:
            _hide(self)
            if fine_factor(abs(touch.y - self.center_y)) < 1:
                return True                 # keep the fine value: no jump to the finger
        return up(self, touch)

    Slider.on_touch_down, Slider.on_touch_move, Slider.on_touch_up = \
        on_touch_down, on_touch_move, on_touch_up
