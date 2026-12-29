# screens/helpers_block.py - Settings: the helper programs (ffmpeg, yt-dlp).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

from core import helpers_core as H
from core import theme
from core.tickbox import TickBox


def _text(text, size=11, color=None):
    lbl = Label(text=text, font_size=sp(size), size_hint_y=None, halign="left", valign="top",
                color=color or theme.MUTED)
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1] + dp(4)))
    return lbl


class HelpersBlock(BoxLayout):
    def __init__(self, auto, on_auto, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6), **kw)
        self.bind(minimum_height=self.setter("height"))
        self.rows, self._tick = {}, None
        for name in H.HELPERS:
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
            state = Label(font_size=sp(12), halign="left", valign="middle")
            state.bind(size=lambda w, v: setattr(w, "text_size", v))
            get = Button(size_hint_x=None, width=dp(116), font_size=sp(12))
            get.bind(on_release=lambda w, n=name: self.get(n))
            drop = Button(text="Remove", size_hint_x=None, width=dp(76), font_size=sp(12))
            drop.bind(on_release=lambda w, n=name: (H.remove(n), self.refresh()))
            for widget in (state, get, drop):
                row.add_widget(widget)
            self.add_widget(row)
            self.add_widget(_text(H.ABOUT[name]))
            self.rows[name] = (state, get, drop)
        self.auto = TickBox("Download missing ones when Srboli starts", active=auto,
                            size_hint_x=1, size_hint_y=None, height=dp(40))
        self.auto.bind(active=lambda w, v: on_auto(v))
        self.add_widget(self.auto)
        self.refresh()

    def refresh(self, *a):
        busy = False
        for name, (state, get, drop) in self.rows.items():
            s = H.status(name)
            working = s["note"].startswith("downloading")
            busy = busy or working
            where = "Srboli's own copy" if s["ours"] else ("ready" if s["found"] else "missing")
            state.text = f"{name}: {s['note'] or where}"
            get.text = "Update" if s["ours"] else f"Download ~{s['mb']} MB"
            # a copy the computer brought is its owner's business
            get.disabled = working or not s["can"] or bool(s["found"] and not s["ours"])
            drop.disabled = working or not s["ours"]
        if busy and self._tick is None:
            self._tick = Clock.schedule_interval(self.refresh, 0.5)
        elif not busy and self._tick is not None:
            self._tick.cancel()
            self._tick = None

    def get(self, name):
        def run():
            try:
                H.install(name)
            except Exception:
                pass                        # the reason is in the row
            Clock.schedule_once(self.refresh)
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
        Clock.schedule_once(self.refresh, 0.2)
        if self._tick is None:
            self._tick = Clock.schedule_interval(self.refresh, 0.5)
