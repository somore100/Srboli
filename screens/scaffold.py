# screens/scaffold.py - the common frame of a tool screen: a top bar (Back to
# the dashboard, the title, optional action buttons on the right) and a content
# area with theme padding that never stretches wider than theme.MAX_CONTENT_W.
#
#   class MyScreen(ToolScreen):
#       title = "My tool"
#       def __init__(self, **kw):
#           super().__init__(**kw)
#           self.body.add_widget(...)          # the tool's own widgets
#
# Pass actions=[Button(...), ...] to put buttons in the top bar. A screen that
# is converted drops its own title label and its own Back button.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.anchorlayout import AnchorLayout
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from core import help_texts
from core import theme

FLEX_MIN = dp(130)          # what a list or picture needs to still be usable


class ToolScreen(Screen):
    title = "Tool"

    def __init__(self, actions=(), **kw):
        super().__init__(**kw)
        outer = BoxLayout(orientation="vertical", padding=theme.PAD["l"],
                          spacing=theme.PAD["s"])

        bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
        back = Button(text="< Back", size_hint_x=None, width=dp(84),
                      font_size=sp(13))
        back.bind(on_release=self.go_back)
        bar.add_widget(back)
        self.title_label = Label(text=f"[b]{self.title}[/b]", markup=True,
                                 font_size=theme.FONT["title"], halign="left",
                                 valign="middle")
        self.title_label.bind(size=lambda w, v: setattr(w, "text_size", v))
        bar.add_widget(self.title_label)
        if self.name in help_texts.HELP:
            ask = Button(text="?", size_hint_x=None, width=dp(44), font_size=sp(16))
            ask.bind(on_release=lambda *a: help_texts.show(self.name))
            bar.add_widget(ask)
        for a in actions:
            bar.add_widget(a)
        if hasattr(self, "send_out"):
            from screens import send_to
            bar.add_widget(send_to.button(self, size_hint_x=None, width=dp(84)))
        outer.add_widget(bar)

        # content: centred, at most MAX_CONTENT_W wide. In a window too short for
        # it the page scrolls; squeezed, the rows used to slide over each other.
        holder = AnchorLayout(anchor_x="center", anchor_y="top", size_hint_y=None)
        self.body = BoxLayout(orientation="vertical", spacing=theme.PAD["s"],
                              size_hint_x=None)
        holder.bind(width=lambda w, v: setattr(
            self.body, "width", min(v, theme.MAX_CONTENT_W)))
        holder.add_widget(self.body)
        self._page = ScrollView(do_scroll_x=False, do_scroll_y=False)
        self._page.add_widget(holder)
        self._holder_box = holder
        self._fit = Clock.create_trigger(self._fit_page, -1)
        self._watched = set()
        self._page.bind(height=self._fit)
        self.body.bind(children=self._fit, spacing=self._fit)
        outer.add_widget(self._page)
        self.add_widget(outer)

    def _needed_height(self):
        """The least height the content can be shown in."""
        total = self.body.padding[1] + self.body.padding[3]
        for w in self.body.children:
            if w not in self._watched:
                self._watched.add(w)
                w.bind(height=self._maybe_fit, size_hint_y=self._fit)
            if w.size_hint_y is None:
                total += w.height
            elif type(w) is not Widget:          # a list, picture, ... (not a spacer)
                total += FLEX_MIN
        return total + self.body.spacing * max(len(self.body.children) - 1, 0)

    def _maybe_fit(self, widget, height):
        if widget.size_hint_y is None:           # flexible ones change with the page itself
            self._fit()

    def _fit_page(self, *a):
        needed, room = self._needed_height(), self._page.height
        short = needed > room + 1
        self._holder_box.height = max(needed, room)
        self._page.do_scroll_y = short
        if not short:
            self._page.scroll_y = 1

    def go_back(self, *a):
        if self.manager:
            self.manager.current = "dashboard"
