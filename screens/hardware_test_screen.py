# screens/hardware_test_screen.py - Screen & Keyboard Test: which keys register when held
# together (keyboard "ghosting"), and full-screen plain colours to find dead pixels.
# Logic: core/hardware_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.core.window import Keyboard, Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.utils import platform

from core import hardware_core as core
from core import theme
from screens.scaffold import ToolScreen

HOLD = 0.8                  # press this long to leave the colours
_NAMES = {}
for _name, _code in Keyboard.keycodes.items():
    _NAMES.setdefault(_code, _name)


ARROWS = {273: "Up", 274: "Down", 275: "Right", 276: "Left"}


def key_name(code):
    if 32 < code < 127:
        return chr(code)
    name = ARROWS.get(code) or _NAMES.get(code) or f"key {code}"
    return name.replace("numpad", "num ").capitalize()


class Colours(ModalView):
    """Tap or arrows: next colour. Press and hold, or Esc: leave."""

    def __init__(self, **kw):
        super().__init__(size_hint=(1, 1), auto_dismiss=False, **kw)
        self.index = 0
        self._hold = None
        self._was_full = Window.fullscreen
        self.hint = Label(text="Tap: next colour.   Press and hold: leave.", font_size=sp(15),
                          color=(0.45, 0.45, 0.45, 1))
        self.add_widget(self.hint)
        self.bind(pos=self.paint, size=self.paint)
        self.paint()

    def paint(self, *a):
        self.hint.canvas.before.clear()
        with self.hint.canvas.before:
            Color(*core.COLOURS[self.index][1], 1)
            Rectangle(pos=self.pos, size=self.size)

    def step(self, by=1):
        self.index = (self.index + by) % len(core.COLOURS)
        self.hint.text = ""                         # nothing on the colour being checked
        self.paint()

    def on_pre_open(self):                          # at once, not after the fade
        if platform != "android":
            Window.fullscreen = "auto"
        Window.bind(on_key_down=self._key)

    def on_dismiss(self):
        Window.unbind(on_key_down=self._key)
        self._stop()
        if platform != "android":
            Window.fullscreen = self._was_full

    def _key(self, window, code, *a):
        if code == 27:
            self.dismiss()
        elif code == 276:
            self.step(-1)
        else:
            self.step()
        return True

    def _stop(self):
        if self._hold is not None:
            self._hold.cancel()
            self._hold = None

    def on_touch_down(self, touch):
        if getattr(touch, "is_mouse_scrolling", False):
            return True
        touch.grab(self)
        self._hold = Clock.schedule_once(lambda dt: self._held(), HOLD)
        return True

    def _held(self):
        self._hold = None
        self.dismiss()

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            if self._hold is not None:              # a tap, not a hold
                self._stop()
                self.step()
        return True


class HardwareTestScreen(ToolScreen):
    title = "Screen & Keyboard Test"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.keys = core.Keys()
        colours = Button(text="Dead pixel check (full-screen colours)", size_hint_y=None,
                         height=dp(48), font_size=sp(14))
        colours.bind(on_release=lambda *a: self.show_colours())
        self.body.add_widget(colours)

        how = ("Hold several keys at once. A key that is missing from the list while you "
               "hold it is not getting through. The system may keep some shortcuts to itself.")
        if platform == "android":
            how = "Needs a keyboard plugged in or paired. " + how
        self.body.add_widget(self._text(how, 12, 58, theme.MUTED))
        self.held = self._text("", 22, 90)
        self.body.add_widget(self.held)
        self.most = self._text("", 14, 56, theme.SUCCESS)
        self.body.add_widget(self.most)
        self.seen = self._text("", 12, 80, theme.MUTED)
        self.body.add_widget(self.seen)
        clear = Button(text="Start again", size_hint_y=None, height=dp(44), font_size=sp(13))
        clear.bind(on_release=lambda *a: self.clear())
        self.body.add_widget(clear)
        self.show_keys()

    @staticmethod
    def _text(text, size, height, color=None):
        label = Label(text=text, font_size=sp(size), size_hint_y=None, height=dp(height),
                      halign="center", valign="middle")
        if color:
            label.color = color
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
        return label

    def on_enter(self, *a):
        Window.bind(on_key_down=self.key_down, on_key_up=self.key_up)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self.key_down, on_key_up=self.key_up)

    def key_down(self, window, code, *a):
        if code == 27 and platform == "android":    # the phone's Back button still leaves
            return False
        self.keys.down(key_name(code))
        self.show_keys()
        return True                                 # Esc, Ctrl+K... are only being tested

    def key_up(self, window, code, *a):
        self.keys.up(key_name(code))
        self.show_keys()
        return True

    def clear(self):
        self.keys.clear()
        self.show_keys()

    def show_keys(self):
        k = self.keys
        self.held.text = " + ".join(k.held) if k.held else "Press some keys"
        self.most.text = (f"Most at once: {k.most}  ({' + '.join(k.most_keys)})"
                          if k.most else "")
        self.seen.text = ("Keys that have worked: " + ", ".join(k.seen)) if k.seen else ""

    def show_colours(self):
        view = Colours()
        view.open()
        return view
