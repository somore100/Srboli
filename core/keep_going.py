# core/keep_going.py - computer only: closing the window while music plays or a video
# downloads can leave Srboli running out of sight. It quits by itself when both are
# done; opening Srboli again brings the window back.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from core import theme


def _screen(sm, name):
    return sm.get_screen(name) if sm.has_screen(name) else None


def jobs(sm):
    """What closing now would cut off, in words."""
    found = []
    music = _screen(sm, "music")
    if music and music.playing and not music.paused:
        found.append("Music is playing")
    video = _screen(sm, "video_dl")
    if video and video._busy and not video._paused:
        found.append("A video is downloading")
    return found


class KeepGoing:
    def __init__(self, app, sm, window):
        self.app, self.sm, self.window = app, sm, window
        self.hidden, self.popup, self._watch = False, None, None
        window.bind(on_request_close=self.on_close)

    def on_close(self, *a, source=None, **kw):
        """True keeps the window: the question is on screen."""
        if source == "keyboard" or self.popup:      # Escape is not closing; twice is "quit"
            return False
        found = jobs(self.sm)
        if not found:
            return False
        self.ask(" and ".join(found))
        return True

    def ask(self, what):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        text = Label(text=f"{what}. Keep it going in the background?\n\n"
                          "To get the window back, open Srboli again.",
                     font_size=sp(14), halign="center", valign="middle")
        text.bind(size=lambda w, v: setattr(w, "text_size", v))
        box.add_widget(text)
        keep = Button(text="Keep going in the background", size_hint_y=None, height=dp(46),
                      background_color=theme.ACCENT)
        quit_ = Button(text="Quit Srboli", size_hint_y=None, height=dp(46))
        box.add_widget(keep)
        box.add_widget(quit_)
        popup = Popup(title="Close Srboli?", content=box, size_hint=(0.9, None), height=dp(270))
        popup.bind(on_dismiss=lambda *a: setattr(self, "popup", None))
        keep.bind(on_release=lambda *a: (popup.dismiss(), self.hide()))
        quit_.bind(on_release=lambda *a: (popup.dismiss(), self.app.stop()))
        popup.keep, popup.quit = keep, quit_
        self.popup = popup
        popup.open()

    def hide(self):
        self.hidden = True
        self.window.hide()
        self._watch = Clock.schedule_interval(self.check, 2.0)

    def show(self):
        if self._watch:
            self._watch.cancel()
            self._watch = None
        if self.hidden:
            self.hidden = False
            self.window.show()

    def check(self, *a):
        video = _screen(self.sm, "video_dl")
        if video and getattr(video, "_asking", None):   # it needs an answer
            self.show()
        elif not jobs(self.sm):
            self.app.stop()
