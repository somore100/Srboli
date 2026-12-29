# core/format_picker.py - choose a format from a sorted list: the categories on the left,
# their formats as a grid on the right, and a search over all of them.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

ON, OFF, CHOSEN = (0.20, 0.36, 0.56, 1), (0.19, 0.20, 0.24, 1), (0.20, 0.45, 0.75, 1)
CELL = 84                       # dp: the narrowest a format button gets


class Picker(Popup):
    """groups: [(category, [format, ...])]. on_pick(format), or on_pick(none_value)."""

    def __init__(self, title, groups, current, on_pick, none_label=None, none_value="-", **kw):
        self.groups = [(name, list(values)) for name, values in groups if values]
        self._current, self._on_pick = current, on_pick
        self.category = next((n for n, v in self.groups if current in v),
                             self.groups[0][0] if self.groups else "")
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        self.search = TextInput(multiline=False, write_tab=False, hint_text="Search format",
                                size_hint_y=None, height=dp(40), font_size=sp(14))
        self.search.bind(text=lambda *a: self._fill(), on_text_validate=lambda *a: self._enter())
        box.add_widget(self.search)
        body = BoxLayout(spacing=dp(6))
        self._cats = BoxLayout(orientation="vertical", spacing=dp(4), size_hint_x=None,
                               width=dp(104))
        self._cat_btns = {}
        for name, _values in self.groups:
            b = Button(text=name, font_size=sp(13), size_hint_y=None, height=dp(44))
            b.bind(on_release=lambda w, n=name: self.show(n))
            self._cats.add_widget(b)
            self._cat_btns[name] = b
        self._cats.add_widget(BoxLayout())          # keeps the categories at the top
        body.add_widget(self._cats)
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(4))
        self.grid = GridLayout(cols=3, spacing=dp(6), size_hint_y=None)
        def cells(grid, width):             # equal cells, however few formats there are
            grid.cols = max(2, int(width // dp(CELL + 6)))
            grid.col_default_width = (width - (grid.cols - 1) * dp(6)) / grid.cols - 1
        self.grid.col_force_default = True
        self.grid.bind(minimum_height=self.grid.setter("height"), width=cells)
        scroll.add_widget(self.grid)
        body.add_widget(scroll)
        box.add_widget(body)
        if none_label:
            skip = Button(text=none_label, font_size=sp(13), size_hint_y=None, height=dp(44))
            skip.bind(on_release=lambda *a: self.pick(none_value))
            box.add_widget(skip)
        kw.setdefault("size_hint", (0.92, 0.8))
        super().__init__(title=title, content=box, **kw)
        self._fill()

    def show(self, category):
        self.category = category
        self.search.text = ""
        self._fill()

    def shown(self):
        """The formats in the grid: the category's, or every match while searching."""
        words = self.search.text.strip().lower().lstrip(".")
        if words:
            found = [v for _n, values in self.groups for v in values if words in v.lower()]
            return list(dict.fromkeys(found))
        return next((v for n, v in self.groups if n == self.category), [])

    def _fill(self):
        searching = bool(self.search.text.strip())
        for name, b in self._cat_btns.items():
            b.background_color = ON if name == self.category and not searching else OFF
        self.grid.clear_widgets()
        for value in self.shown():
            b = Button(text=value.upper(), font_size=sp(14), size_hint_y=None, height=dp(48),
                       background_color=CHOSEN if value == self._current else OFF)
            b.bind(on_release=lambda w, v=value: self.pick(v))
            self.grid.add_widget(b)
        if not self.grid.children:
            self.grid.add_widget(Label(text="No match", size_hint_y=None, height=dp(48),
                                       font_size=sp(13)))

    def _enter(self):
        if len(self.shown()) >= 1 and self.search.text.strip():
            self.pick(self.shown()[0])

    def pick(self, value):
        self.dismiss()
        self._on_pick(value)
