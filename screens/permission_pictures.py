# screens/permission_pictures.py - "allow it" steps as small drawn pictures of the
# phone's Settings pages, with the thing to press ringed. Drawn here (no image
# files), so it shows the same on any screen size.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

RING = (1.0, 0.55, 0.15, 1)
PAGE, ROW, WHITE = (0.02, 0.02, 0.03, 1), (0.13, 0.13, 0.15, 1), (1, 1, 1, 1)

# (what to do, page title, rows, index of the ringed row or "dots", row with a switch)
STEPS = [
    ("1. Press Open in Settings and switch it on. If it switches on, you are done.",
     "Appear on top", ["Srboli", "Allow permission"], 1, 1),
    ("2. Only if Android says it is restricted: press App info, then the three dots "
     "at the top right.", "App info: Srboli", ["Notifications", "Permissions", "Storage"], "dots", None),
    ("3. Choose Allow restricted settings (it shows only after step 1 was blocked), "
     "then confirm with fingerprint or PIN.", "Menu", ["Allow restricted settings"], 0, None),
    ("4. On the App info page scroll to the bottom, press Appear on top and switch it on.",
     "App info: Srboli", ["Battery", "Storage", "Appear on top"], 2, None),
]


class PhonePicture(Widget):
    def __init__(self, title, rows, ringed, switch, **kw):
        super().__init__(size_hint_y=None, height=dp(44 + 40 * len(rows)), **kw)
        self.title, self.rows, self.ringed, self.switch = title, rows, ringed, switch
        self.texts = [Label(text=t, font_size=sp(12), halign="left", valign="middle")
                      for t in [title] + rows]
        self.texts[0].bold = True
        for lb in self.texts:
            self.add_widget(lb)
        self.bind(pos=self.redraw, size=self.redraw)

    def redraw(self, *a):
        w = min(self.width, dp(320))
        x = self.x + (self.width - w) / 2
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*PAGE)
            RoundedRectangle(pos=(x, self.y), size=(w, self.height), radius=[dp(12)])
            y = self.top - dp(36)
            self._place(self.texts[0], x, y, w)
            Color(*WHITE)
            for i in range(3):                       # the three dots
                Ellipse(pos=(x + w - dp(20), y + dp(8 + 6 * i)), size=(dp(4), dp(4)))
            if self.ringed == "dots":
                Color(*RING)
                Line(circle=(x + w - dp(18), y + dp(16), dp(17)), width=dp(2))
            for i, lb in enumerate(self.texts[1:]):
                y = self.top - dp(40) - dp(40) * (i + 1)
                Color(*ROW)
                RoundedRectangle(pos=(x + dp(6), y), size=(w - dp(12), dp(36)), radius=[dp(9)])
                self._place(lb, x + dp(6), y + dp(2), w - dp(12))
                if i == self.switch:
                    Color(0.22, 0.47, 0.97, 1)
                    RoundedRectangle(pos=(x + w - dp(56), y + dp(9)), size=(dp(38), dp(18)), radius=[dp(9)])
                    Color(*WHITE)
                    Ellipse(pos=(x + w - dp(35), y + dp(10)), size=(dp(16), dp(16)))
                if i == self.ringed:
                    Color(*RING)
                    Line(rounded_rectangle=(x + dp(4), y - dp(2), w - dp(8), dp(40), dp(10)), width=dp(2))

    def _place(self, label, x, y, w):
        label.pos = (x + dp(10), y)
        label.size = (w - dp(40), dp(32))
        label.text_size = label.size


def show_steps():
    col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6), padding=dp(2))
    col.bind(minimum_height=col.setter("height"))
    for text, title, rows, ringed, switch in STEPS:
        lb = Label(text=text, font_size=sp(13), size_hint_y=None, halign="left", valign="top")
        lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                texture_size=lambda w, v: setattr(w, "height", v[1] + dp(4)))
        col.add_widget(lb)
        col.add_widget(PhonePicture(title, rows, ringed, switch))
    sv = ScrollView()
    sv.add_widget(col)
    box = BoxLayout(orientation="vertical", spacing=dp(6))
    box.add_widget(sv)
    ok = Button(text="Close", size_hint_y=None, height=dp(44))
    box.add_widget(ok)
    pop = Popup(title="Allowing the floating button (Samsung names)", content=box,
                size_hint=(0.96, 0.92))
    ok.bind(on_release=pop.dismiss)
    pop.open()
    return pop
