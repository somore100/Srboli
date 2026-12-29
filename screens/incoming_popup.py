# screens/incoming_popup.py - "Getting video.mp4..." while a file shared with Srboli is
# copied (Android, core/android_intent.py).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar

from core import android_intent


class IncomingPopup:
    """Call it with (name, bytes copied, bytes in all or 0); name None takes it away."""

    def __init__(self):
        self.pop = None

    def __call__(self, name, copied, total):
        if name is None:
            if self.pop is not None:
                self.pop.dismiss()
                self.pop = None
            return
        if self.pop is None:
            box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
            self.text = Label(font_size=sp(13), halign="center")
            self.text.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
            self.bar = ProgressBar(max=1, size_hint_y=None, height=dp(12))
            stop = Button(text="Cancel", font_size=sp(14), size_hint_y=None, height=dp(44))
            stop.bind(on_release=lambda *a: android_intent.cancel())
            for widget in (self.text, self.bar, stop):
                box.add_widget(widget)
            self.pop = Popup(title="Getting the file", content=box, size_hint=(0.9, None),
                             height=dp(220), auto_dismiss=False)
            self.pop.open()
        of = f" of {total / 1e6:.0f} MB" if total else ""
        self.text.text = f"{name}\n{copied / 1e6:.0f} MB{of}"
        self.bar.value = min(1.0, copied / total) if total else 0
