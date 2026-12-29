# screens/settings_search.py - find a setting by its words: the box above Settings.
# It scrolls to each match and outlines it, opening the group it is in.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import re

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import theme
from screens.settings_groups import top_down


def words_of(widget):
    """What can be read on a widget, without Kivy's [b] marks."""
    text = getattr(widget, "text", "")
    if not isinstance(text, str) or isinstance(widget, TextInput):
        return ""
    return re.sub(r"\[/?[a-z]+(=[^\]]*)?\]", "", text).lower()


class SettingsSearch(BoxLayout):
    def __init__(self, scroll, content, **kw):
        super().__init__(size_hint_y=None, height=dp(40), spacing=dp(6), **kw)
        self.scroll, self.content = scroll, content
        self.groups = None                  # SettingsGroups, set once the page is built
        self.hits, self.at = [], 0
        self._mark = None
        self.box = TextInput(hint_text="Search settings", multiline=False, font_size=sp(14),
                             text_validate_unfocus=False)
        self.box.bind(text=lambda *a: self.find(), on_text_validate=lambda *a: self.go(1))
        self.count = Label(text="", size_hint_x=None, width=dp(64), font_size=sp(12),
                           color=theme.MUTED)
        self.add_widget(self.box)
        self.add_widget(self.count)
        for text, step in (("<", -1), (">", 1)):
            b = Button(text=text, size_hint_x=None, width=dp(40), font_size=sp(14))
            b.bind(on_release=lambda w, s=step: self.go(s))
            self.add_widget(b)

    def find(self):
        query = self.box.text.strip().lower()
        self.hits, self.at = [], 0
        if query:
            every = self.groups.widgets() if self.groups else top_down(self.content)
            self.hits = [w for w in every if query in words_of(w)]
        self._show()

    def go(self, step):
        if self.hits:
            self.at = (self.at + step) % len(self.hits)
            self._show()

    def _show(self):
        if self._mark is not None:
            widget, group = self._mark
            widget.canvas.after.remove_group(group)
            widget.unbind(pos=self._outline, size=self._outline)
            self._mark = None
        if not self.hits:
            self.count.text = "none" if self.box.text.strip() else ""
            return
        self.count.text = f"{self.at + 1} / {len(self.hits)}"
        widget = self.hits[self.at]
        opened = bool(self.groups) and self.groups.reveal(widget)
        self._mark = (widget, "settings_search")
        widget.bind(pos=self._outline, size=self._outline)
        self._outline()
        # a group just opened needs a moment to be laid out
        Clock.schedule_once(lambda dt: self._bring_into_view(widget), 0.15 if opened else 0)

    def _outline(self, *a):
        widget, group = self._mark
        widget.canvas.after.remove_group(group)
        with widget.canvas.after:
            Color(*theme.ACCENT, group=group)
            Line(rectangle=(widget.x, widget.y, widget.width, widget.height), width=dp(1.5),
                 group=group)

    def _bring_into_view(self, widget):
        # a list inside the page has a scroll of its own: inner ones first
        parent = widget.parent
        while parent is not None and parent is not self.scroll.parent:
            if isinstance(parent, ScrollView):
                parent.scroll_to(widget, padding=dp(40), animate=False)
            parent = parent.parent

    # Ctrl+F (Cmd+F) on a computer, only while Settings is in front
    def listen(self, on):
        Window.unbind(on_key_down=self._key)
        if on:
            Window.bind(on_key_down=self._key)

    def _key(self, window, key, scancode, codepoint, modifiers):
        if key == ord("f") and ("ctrl" in modifiers or "meta" in modifiers):
            self.box.focus = True
            self.box.select_all()
            return True
        return False
