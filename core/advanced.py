# core/advanced.py - the rarely needed settings of a screen, folded behind one button.
# The screen shows the few things everybody needs; the rest is a tap away.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button


class Advanced(BoxLayout):
    """add(widget) puts it under the button; it takes room only while open."""

    def __init__(self, title="Advanced", **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6), **kw)
        self.title = title
        self.button = Button(size_hint_y=None, height=dp(40), font_size=sp(13))
        self.button.bind(on_release=lambda *a: self.show(not self.is_open))
        self.box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.box.bind(minimum_height=self.box.setter("height"))
        self.add_widget(self.button)
        self.bind(minimum_height=self.setter("height"))
        self.show(False)

    @property
    def is_open(self):
        return self.box.parent is self

    def add(self, widget):
        self.box.add_widget(widget)
        return widget

    def show(self, open_it):
        if open_it and not self.is_open:
            self.add_widget(self.box)
        elif not open_it and self.is_open:
            self.remove_widget(self.box)
        self.button.text = f"{self.title}  {'-' if open_it else '+'}"
