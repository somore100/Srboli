# screens/gallery_simple.py - Gallery Sorter's "Simple view": one big picture, Undo / Next /
# Delete (which asks first), and the albums as a grid, the ones used last first. The sorting itself (and the
# picture, moved in from the full view) is screens/gallery_sorter_screen.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import time

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import theme

ALBUM = (0.22, 0.34, 0.48, 1)
TILE_H = 46


def _btn(text, action, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: action())
    return b


class SimpleView(BoxLayout):
    def __init__(self, screen, **kw):
        super().__init__(orientation="vertical", spacing=dp(5), padding=dp(6), **kw)
        self.screen = screen
        head = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        head.add_widget(_btn("< Back", lambda: screen._go_back(), size_hint_x=None, width=dp(68)))
        self.count = Label(text="", font_size=sp(13), halign="center", valign="middle")
        self.count.bind(size=lambda w, v: setattr(w, "text_size", v))
        head.add_widget(self.count)
        head.add_widget(_btn("Full view", lambda: screen.set_simple(False), size_hint_x=None,
                             width=dp(82), font_size=sp(12)))
        self.add_widget(head)

        self.picture = BoxLayout()                  # the screen's preview goes in here
        self.add_widget(self.picture)
        self.status = BoxLayout(size_hint_y=None, height=dp(22))    # and its status line
        self.add_widget(self.status)

        acts = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        acts.add_widget(_btn("Undo", lambda: screen._undo()))
        acts.add_widget(_btn("Next >", lambda: screen._step(1),
                             background_color=theme.ACCENT, font_size=sp(15)))
        acts.add_widget(_btn("Delete", lambda: screen._delete(),
                             background_color=(0.7, 0.15, 0.15, 1)))
        self.add_widget(acts)

        bar = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        bar.add_widget(Label(text="Move to album", font_size=sp(12), color=theme.MUTED))
        for text, action in (("All", self.show_all), ("Add", screen._add_albums),
                             ("New", self.new_album)):
            bar.add_widget(_btn(text, action, size_hint_x=None, width=dp(58), font_size=sp(12)))
        self.add_widget(bar)
        scroll = ScrollView(size_hint_y=None, height=dp(TILE_H * 3 + 8), do_scroll_x=False)
        self.grid = GridLayout(cols=3, size_hint_y=None, spacing=dp(4))
        self.grid.bind(minimum_height=self.grid.setter("height"))
        scroll.add_widget(self.grid)
        self.add_widget(scroll)

    def _tile(self, label, path, after=None):
        def go():
            if after:
                after()
            self.screen._sort_to(path)
        b = _btn(label, go, size_hint_y=None, height=dp(TILE_H), background_color=ALBUM,
                 halign="center", valign="middle", shorten=True)
        b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(8), v[1])))
        return b

    def fill(self, albums):
        """[(label, path)], in the order to show."""
        self.grid.clear_widgets()
        for label, path in albums:
            self.grid.add_widget(self._tile(label, path))
        if not albums:
            self.grid.add_widget(Label(text="No albums yet: Add or New", font_size=sp(12),
                                       size_hint_y=None, height=dp(TILE_H), color=theme.MUTED))

    def show_time(self, path, index, total):
        if not path:
            self.count.text = "No pictures"
            return
        try:
            when = time.strftime("%d %b %Y  %H:%M", time.localtime(os.path.getmtime(path)))
        except OSError:
            when = ""
        self.count.text = f"{index + 1} / {total}\n{when}"

    def show_all(self):
        """Every album on one page, with a box to find one by name."""
        albums = self.screen._albums()
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(4))
        find = TextInput(hint_text="Find an album", multiline=False, size_hint_y=None,
                         height=dp(40))
        box.add_widget(find)
        scroll = ScrollView(do_scroll_x=False)
        grid = GridLayout(cols=2, size_hint_y=None, spacing=dp(4))
        grid.bind(minimum_height=grid.setter("height"))
        scroll.add_widget(grid)
        box.add_widget(scroll)
        pop = Popup(title="Move to album", content=box, size_hint=(0.95, 0.9))

        def fill(*a):
            grid.clear_widgets()
            for label, path in albums:
                if find.text.strip().lower() in label.lower():
                    grid.add_widget(self._tile(label, path, after=pop.dismiss))

        find.bind(text=fill)
        fill()
        box.add_widget(_btn("Cancel", pop.dismiss, size_hint_y=None, height=dp(44)))
        pop.open()
        return pop

    def new_album(self):
        name = TextInput(hint_text="Album name", multiline=False, size_hint_y=None,
                         height=dp(40))
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        box.add_widget(name)
        note = Label(text="", font_size=sp(12), size_hint_y=None, height=dp(24))
        box.add_widget(note)
        pop = Popup(title="New album", content=box, size_hint=(0.9, None), height=dp(230))

        def make():
            why = self.screen.new_album(name.text)
            if why:
                note.text = why
            else:
                pop.dismiss()

        box.add_widget(_btn("Create", make, size_hint_y=None, height=dp(44)))
        pop.open()
        return pop
