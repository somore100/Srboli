# screens/floating_button_screen.py - the on/off switch for the floating button
# over other apps (Android). It is off every time Srboli starts: nothing is
# drawn over other apps until the user switches it on here.
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.label import Label

from core import overlay_android as real
from core import theme
from screens.scaffold import ToolScreen

ABOUT = ("A small SRB button that stays on top of other apps. Tap it to come back "
         "to Srboli, hold it to change its size, shape and look, drag it onto the X to "
         "close it. It cannot read or tap anything.")
ALLOW_STEPS = (
    "Android needs one switch from you; no app may turn it on itself.\n\n"
    "1. Press Open in Settings and allow Srboli to display over other apps.\n\n"
    "If Android says the setting is restricted (apps installed from a file): "
    "press App info, tap the three dots at the top right (they appear only after "
    "that blocked attempt), choose Allow restricted settings, then do step 1 again.")


class FloatingButtonScreen(ToolScreen):
    title = "Floating Button"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._poll = None
        self._error = ""
        self.body.add_widget(self._text(ABOUT, dp(72)))
        self.switch = Button(size_hint_y=None, height=dp(64), font_size=sp(16))
        self.switch.bind(on_release=lambda *a: self._do(self.toggle))
        self.body.add_widget(self.switch)
        self.status = self._text("", dp(170))
        self.body.add_widget(self.status)
        self.helpers = []
        for text, fn in (("Open in Settings", real.open_overlay_settings),
                         ("App info (for \"restricted\")", real.open_app_info)):
            b = Button(text=text, size_hint_y=None, height=dp(46), font_size=sp(13))
            b.bind(on_release=lambda w, fn=fn: self._do(fn))
            self.helpers.append(b)
            self.body.add_widget(b)
        self.refresh()

    def _text(self, text, height):
        lb = Label(text=text, font_size=sp(13), size_hint_y=None, height=height,
                   halign="left", valign="top")
        lb.bind(size=lambda w, v: setattr(w, "text_size", v))
        return lb

    def _do(self, fn):
        self._error = ""
        try:
            fn()
        except Exception as e:
            self._error = f"That didn't work: {e}"
        self.refresh()

    def toggle(self):
        if real.is_shown():
            real.hide()
        elif real.is_on():
            real.show()
        else:
            real.open_overlay_settings()

    def refresh(self, *a):
        phone = real.supported()
        shown = phone and real.is_shown()
        allowed = phone and real.is_on()
        self.switch.disabled = not phone
        self.switch.text = ("On - press to turn off" if shown
                            else "Off - press to turn on")
        self.switch.background_color = theme.ACCENT if shown else (1, 1, 1, 1)
        for b in self.helpers:
            b.disabled = not phone
        if self._error:
            self.status.text = self._error
        elif not phone:
            self.status.text = "This works on Android phones only."
        elif shown:
            self.status.text = "The SRB button is showing. Open any app to try it."
        elif allowed:
            self.status.text = "It is allowed, and off."
        else:
            self.status.text = ALLOW_STEPS

    # the answer can change outside this screen: Android's settings page, or
    # "Close floating button" on the button itself
    def on_pre_enter(self, *a):
        self.refresh()
        self._poll = self._poll or Clock.schedule_interval(self.refresh, 0.5)

    def on_leave(self, *a):
        if self._poll:
            self._poll.cancel()
            self._poll = None
