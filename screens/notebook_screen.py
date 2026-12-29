# screens/notebook_screen.py - a notebook (pages) and a diary (one text per day),
# side by side as two tabs. Both save by themselves.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.scrollview import ScrollView
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from app_data import get_data_dir
from core import notes_core as core
from core import export_core
from core import safe_write
from core import theme
from screens.month_grid import MonthGrid
from screens.scaffold import ToolScreen


def _button(text, fn, **kw):
    b = Button(text=text, font_size=sp(14), **kw)
    b.bind(on_release=lambda *a: fn())
    return b


def _row(*widgets, height=42):
    row = BoxLayout(size_hint_y=None, height=dp(height), spacing=theme.PAD["s"])
    for w in widgets:
        row.add_widget(w)
    return row


class NotebookScreen(ToolScreen):
    title = "Notebook & Diary"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.store = core.Store(get_data_dir())
        self.note = None
        self.day = datetime.date.today().isoformat()
        self._loading = False
        self._save_later = Clock.create_trigger(lambda dt: self.save(), 0.8)

        self.tabs = {k: _button(t, lambda k=k: self.show(k))
                     for k, t in (("notes", "Notebook"), ("diary", "Diary"))}
        self.body.add_widget(_row(*self.tabs.values()))

        def small(text, fn, width):
            return _button(text, fn, size_hint_x=None, width=dp(width))

        self.books = Spinner(font_size=sp(13))
        self.books.bind(text=lambda w, v: self._book_picked(v))
        self.books_row = _row(self.books, small("New notebook", self.new_book, 112),
                              small("Rename", self.ask_rename, 72))
        self.prev = small("<", lambda: self.turn(-1), 40)
        self.pages = Spinner(font_size=sp(13), shorten=True, halign="center", valign="middle")
        self.pages.bind(text=lambda w, v: self._page_picked(v),
                        size=lambda w, v: setattr(w, "text_size", (v[0] - dp(8), v[1])))
        self.next = small(">", lambda: self.turn(1), 40)
        self.notes_top = _row(self.prev, self.pages, self.next,
                              small("+ Page", self.new_page, 70),
                              small("Delete", self.ask_delete, 66))
        self.title_box = TextInput(hint_text="Title", multiline=False, font_size=sp(15),
                                   size_hint_y=None, height=dp(40))

        self.day_label = Label(font_size=sp(14))
        self.month_btn = small("Month", self.toggle_month, 68)
        self.diary_top = _row(
            small("<", lambda: self.go_day(-1), 44), self.day_label,
            small(">", lambda: self.go_day(1), 44),
            small("Today", self.go_today, 64), self.month_btn)

        self.month_label = Label(font_size=sp(15))
        self.month_top = _row(
            small("<", lambda: self.go_month(-1), 44), self.month_label,
            small(">", lambda: self.go_month(1), 44), small("Back", self.toggle_month, 68))
        self.grid = MonthGrid(self.open_day)
        self.found = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.found.bind(minimum_height=self.found.setter("height"))
        self.month_view = BoxLayout(orientation="vertical", spacing=theme.PAD["s"])
        self.month_view.add_widget(self.grid)
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(self.found)
        self.month_view.add_widget(scroll)
        self.month = None               # (year, month) while the month view is open

        self.head = BoxLayout(orientation="vertical", size_hint_y=None,
                              spacing=theme.PAD["s"])
        self.head.bind(minimum_height=self.head.setter("height"))
        self.body.add_widget(self.head)
        self.text = TextInput(font_size=sp(15))
        self.page = BoxLayout()
        self.body.add_widget(self.page)
        self.export_btn = _button("Export as a text file", self.export, size_hint_y=None,
                                  height=dp(40))
        self.body.add_widget(self.export_btn)
        self.text.bind(text=lambda *a: self._changed())
        self.title_box.bind(text=lambda *a: self._changed())
        self.mode = None
        self.show("notes")
        app = App.get_running_app()
        if app:                     # a phone may close the app without leaving the screen
            app.bind(on_pause=lambda *a: self.save(), on_stop=lambda *a: self.save())

    # -- keeping it ----------------------------------------------------------
    def _changed(self):
        if not self._loading:
            self._dirty = True
            self._save_later()

    def save(self):
        if not getattr(self, "_dirty", False):
            return
        try:
            if self.mode == "diary":
                self.store.set_diary(self.day, self.text.text)
            else:
                self.note["title"], self.note["text"] = self.title_box.text, self.text.text
                self.store.save_notes()
                self._list_pages()
            self._dirty = False
        except OSError as e:
            self.title_label.text = f"[b]Not saved: {e.strerror}[/b]"
        else:
            self.title_label.text = f"[b]{self.title}[/b]"

    def on_leave(self, *a):
        self.save()

    def on_pre_enter(self, *a):
        if not getattr(self, "_dirty", False):
            current = self._index_of(self.note)
            self.store.load()       # a restored backup may have changed the files
            self.note = self.store.notes[current] if current < len(self.store.notes) else None
            self.show(self.mode)

    # -- what is shown -------------------------------------------------------
    def _index_of(self, note):
        return next((i for i, n in enumerate(self.store.notes) if n is note), 0)

    def show(self, mode):
        self.save()
        self.mode = mode
        for key, b in self.tabs.items():
            b.background_color = theme.ACCENT if key == mode else theme.button_colour()
        self.head.clear_widgets()
        self.page.clear_widgets()
        if mode == "notes":
            if self.note is None:
                self.note = self.store.notes[0] if self.store.notes else self.store.new_note()
            for w in (self.books_row, self.notes_top, self.title_box):
                self.head.add_widget(w)
            self.page.add_widget(self.text)
            self._list_pages()
            self._fill(self.note.get("title", ""), self.note.get("text", ""), "Write here")
        elif self.month:
            self.head.add_widget(self.month_top)
            self.page.add_widget(self.month_view)
            self._show_month()
        else:
            self.head.add_widget(self.diary_top)
            self.page.add_widget(self.text)
            date = datetime.date.fromisoformat(self.day)
            self.day_label.text = date.strftime("%a %d %b %Y")
            self._fill("", self.store.diary.get(self.day, ""), "How was the day?")

    def _fill(self, title, text, hint):
        self._loading = True
        self.title_box.text, self.text.text = title, text
        self.text.hint_text = hint
        self._loading = False

    # -- notebooks and their pages --------------------------------------------
    def _book(self):
        return core.book_of(self.note)

    def _list_pages(self):
        pages = self.store.pages(self._book())
        labels = [f"{i}/{len(pages)}  {core.note_name(n)}" for i, n in enumerate(pages, 1)]
        here = next(i for i, n in enumerate(pages) if n is self.note)
        was, self._loading = self._loading, True
        self.books.values = self.store.books()
        self.books.text = self._book()
        self.pages.values = labels
        self.pages.text = labels[here]
        self.prev.disabled, self.next.disabled = here == 0, here == len(pages) - 1
        self._loading = was

    def _open(self, note):
        self.note = note
        self.show("notes")

    def _book_picked(self, book):
        if not self._loading and book in self.store.books() and book != self._book():
            self.save()
            self._open(self.store.pages(book)[0])

    def _page_picked(self, label):
        if self._loading or label not in self.pages.values:
            return
        index = self.pages.values.index(label)
        self.save()
        self._open(self.store.pages(self._book())[index])

    def turn(self, step):
        self.save()
        pages = self.store.pages(self._book())
        here = next(i for i, n in enumerate(pages) if n is self.note)
        self._open(pages[max(0, min(len(pages) - 1, here + step))])

    def new_page(self):
        self.save()
        self._open(self.store.new_note(self._book()))

    def new_book(self):
        self.save()
        note = self.store.new_note(self.store.free_book_name())
        self.store.save_notes()
        self._open(note)

    def ask_rename(self):
        self.save()
        lay = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        pop = Popup(title="Notebook name", content=lay, size_hint=(0.9, None), height=dp(200),
                    pos_hint={"top": 0.9})      # clear of the phone's keyboard
        box = TextInput(text=self._book(), multiline=False, size_hint_y=None, height=dp(42))
        lay.add_widget(box)

        def yes():
            if self.store.rename_book(self._book(), box.text):
                pop.dismiss()
                self.show("notes")
            else:
                pop.title = "That name is empty or taken"
        box.bind(on_text_validate=lambda *a: yes())
        lay.add_widget(_row(_button("Rename", yes), _button("Cancel", pop.dismiss)))
        pop.open()

    # -- the diary's month -----------------------------------------------------
    def toggle_month(self):
        self.save()
        date = datetime.date.fromisoformat(self.day)
        self.month = None if self.month else (date.year, date.month)
        self.show("diary")

    def go_month(self, step):
        self.month = core.shift_month(*self.month, step)
        self._show_month()

    def open_day(self, day):
        self.day, self.month = day, None
        self.show("diary")

    def _show_month(self):
        year, month = self.month
        self.month_label.text = datetime.date(year, month, 1).strftime("%B %Y")
        self.grid.show(year, month, set(self.store.diary), self.day)
        self.found.clear_widgets()
        for day in sorted(d for d in self.store.diary if d.startswith(f"{year:04}-{month:02}-")):
            first = self.store.diary[day].strip().splitlines()[0]
            b = _button(f"{int(day[-2:])}:  {first[:60]}", lambda d=day: self.open_day(d),
                        size_hint_y=None, height=dp(38), halign="left", valign="middle",
                        shorten=True)
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
            self.found.add_widget(b)

    def export(self, folder=None):
        """The notebook on screen, or the whole diary, as one text file."""
        self.save()
        if self.mode == "diary":
            name, text = "Diary.txt", self.store.diary_text()
        else:
            book = self._book()
            name = "".join(c if c.isalnum() or c in " -_" else "_" for c in book) + ".txt"
            text = self.store.book_text(book)
        try:
            if not text:
                raise OSError("There is nothing to export yet.")
            path = safe_write.unique_path(folder or export_core.export_dir(), name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError as e:
            path, told = None, str(e)
        else:
            told = f"Saved to {path}"
        label = Label(text=told, font_size=sp(13), halign="center", valign="middle")
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
        Popup(title="Export", content=label, size_hint=(0.9, None), height=dp(220)).open()
        return path

    def ask_delete(self):
        lay = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        pop = Popup(title="Delete this page?", content=lay, size_hint=(0.85, None),
                    height=dp(200))
        lay.add_widget(Label(text=core.note_name(self.note)))

        def yes():
            pop.dismiss()
            self.delete_page()
        lay.add_widget(_row(_button("Delete", yes), _button("Keep", pop.dismiss)))
        pop.open()

    def delete_page(self):
        self._dirty = False
        pages = self.store.pages(self._book())
        here = next(i for i, n in enumerate(pages) if n is self.note)
        self.store.delete_note(self.note)
        del pages[here]
        self.note = pages[min(here, len(pages) - 1)] if pages else None
        self.show("notes")

    def go_day(self, days):
        self.save()
        self.day = core.shift_day(self.day, days)
        self.show("diary")

    def go_today(self):
        self.save()
        self.day = datetime.date.today().isoformat()
        self.month = None
        self.show("diary")
