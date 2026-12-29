# screens/file_search_popup.py - "Advanced search" in the File Explorer: a name
# and one button; text inside, size and date behind "More". Logic: core/file_search_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading
import time

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import file_search_core as core
from core import theme
from core.file_inspect_core import human_size

SHOWN = 200
SIZES = {"Any size": (0, 0), "Under 1 MB": (0, 1_000_000), "Over 1 MB": (1_000_000, 0),
         "Over 100 MB": (100_000_000, 0), "Over 1 GB": (1_000_000_000, 0)}
AGES = {"Any time": 0, "Past day": 1, "Past week": 7, "Past month": 31, "Past year": 366}


def _row(h=40):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


def _button(text, on_release, **kw):
    b = Button(text=text, font_size=sp(12), **kw)
    b.bind(on_release=lambda *a: on_release())
    return b


class FileSearch(Popup):
    def __init__(self, folder, name, on_open, on_show):
        """on_open(path) opens a file; on_show(folder) goes there in the explorer."""
        self.folder, self.on_open, self.on_show = folder, on_open, on_show
        self._busy = self._cancel = False
        self.hidden = False
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        super().__init__(title=f"Search in {os.path.basename(folder) or folder} "
                               "and the folders inside",
                         content=box, size_hint=(0.96, 0.96))

        top = _row()
        self.name_in = TextInput(text=name, hint_text="Name (part of it, or *.pdf)",
                                 multiline=False, font_size=sp(13))
        self.name_in.bind(on_text_validate=lambda *a: self.start())
        top.add_widget(self.name_in)
        self.go_btn = _button("Search", self.toggle, size_hint_x=None, width=dp(86),
                              background_color=(0.2, 0.55, 0.2, 1))
        top.add_widget(self.go_btn)
        box.add_widget(top)

        self.more_btn = _button("More: text inside, size, date", self.toggle_advanced,
                                size_hint_y=None, height=dp(32))
        box.add_widget(self.more_btn)
        self.advanced = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None,
                                  height=0)
        self.text_in = TextInput(hint_text="Text inside the file", multiline=False,
                                 font_size=sp(13), size_hint_y=None, height=dp(38))
        self.text_in.bind(on_text_validate=lambda *a: self.start())
        self.size_pick = Spinner(text="Any size", values=list(SIZES), font_size=sp(12))
        self.age_pick = Spinner(text="Any time", values=list(AGES), font_size=sp(12))
        self.hidden_btn = _button("Hidden: off", self._flip_hidden)
        self._filters = _row(38)
        for w in (self.size_pick, self.age_pick, self.hidden_btn):
            self._filters.add_widget(w)
        box.add_widget(self.advanced)

        self.status = Label(text="Type a name, then Search.", font_size=sp(11),
                            color=theme.MUTED, size_hint_y=None, height=dp(34),
                            halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        box.add_widget(self.status)

        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroller = ScrollView(do_scroll_x=False, bar_width=dp(8),
                              scroll_type=["bars", "content"])
        scroller.add_widget(self.list_box)
        box.add_widget(scroller)
        box.add_widget(_button("Close", self.dismiss, size_hint_y=None, height=dp(42)))
        self.bind(on_dismiss=lambda *a: setattr(self, "_cancel", True))

    def toggle_advanced(self):
        if self.advanced.children:
            self.advanced.clear_widgets()
            self.advanced.height = 0
        else:
            self.advanced.add_widget(self.text_in)
            self.advanced.add_widget(self._filters)
            self.advanced.height = dp(82)

    def _flip_hidden(self):
        self.hidden = not self.hidden
        self.hidden_btn.text = "Hidden: on" if self.hidden else "Hidden: off"

    def toggle(self):
        if self._busy:
            self._cancel = True
        else:
            self.start()

    def start(self):
        if self._busy:
            return
        # what is folded away doesn't count
        more = bool(self.advanced.children)
        text = self.text_in.text if more else ""
        least, most = SIZES[self.size_pick.text] if more else (0, 0)
        days = AGES[self.age_pick.text] if more else 0
        name = self.name_in.text.strip()
        if not (name or text or least or most or days):
            self.status.text = "Type a name, or pick something under More."
            return
        self._busy, self._cancel = True, False
        self.go_btn.text = "Stop"
        self.list_box.clear_widgets()
        self.status.text = "Searching..."
        options = dict(name=name, text=text, min_size=least, max_size=most,
                       newer_than=time.time() - days * 86400 if days else 0,
                       hidden=self.hidden and more)

        def progress(looked, found):
            Clock.schedule_once(lambda dt: self._busy and setattr(
                self.status, "text", f"Looked at {looked:,} files, found {found}..."))

        def run():
            res = err = None
            try:
                res = core.search(self.folder, progress=progress,
                                  cancelled=lambda: self._cancel, **options)
            except Exception as e:                  # never crash the app
                err = str(e) or "The search failed."
            Clock.schedule_once(lambda dt: self._done(res, err))

        threading.Thread(target=run, daemon=True).start()

    def _done(self, res, err):
        self._busy = False
        self.go_btn.text = "Search"
        if err:
            self.status.text = err
            return
        self.result = res
        said = f"{len(res.hits)} found" if res.hits else "Nothing found"
        if res.stopped == "limit":
            said = f"The first {len(res.hits)}; narrow the search to see the rest"
        elif res.stopped == "cancelled":
            said += " before you stopped"
        if res.unread:
            said += f". {res.unread} couldn't be looked into (too big or locked)"
        self.status.text = said + "."
        for path, size, mtime, found in res.hits[:SHOWN]:
            self._add(path, size, mtime, found)

    def _add(self, path, size, mtime, found):
        folder = path.endswith(os.sep)
        rel = os.path.relpath(path, self.folder) + (os.sep if folder else "")
        about = "folder" if folder else (
            f"{human_size(size)}, {time.strftime('%d %b %Y', time.localtime(mtime))}")
        b = Button(font_size=sp(11), size_hint_y=None, height=dp(46), halign="left",
                   valign="middle")

        def fit(w, v):
            # two lines that never wrap: the end of the path, the start of what was found
            room = max(20, int((v[0] - dp(16)) / (sp(11) * 0.56)))
            where = rel if len(rel) <= room else "..." + rel[-(room - 3):]
            what = found or about
            what = what if len(what) <= room else what[:room - 3] + "..."
            w.text_size = (v[0] - dp(14), v[1])
            w.text = f"{where}\n{what}"

        b.bind(size=fit, on_release=lambda *a: self.choose(path))
        fit(b, b.size)
        self.list_box.add_widget(b)

    def choose(self, path):
        if path.endswith(os.sep):
            self.dismiss()
            self.on_show(path.rstrip(os.sep))
            return None
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        pop = Popup(title=os.path.basename(path), content=box, size_hint=(0.85, None),
                    height=dp(240))
        for text, then in (("Open in Srboli", lambda: self.on_open(path)),
                           ("Show in its folder", lambda: self.on_show(os.path.dirname(path)))):
            box.add_widget(_button(text, lambda then=then: (pop.dismiss(), self.dismiss(),
                                                            then())))
        box.add_widget(_button("Cancel", pop.dismiss))
        pop.open()
        return pop
