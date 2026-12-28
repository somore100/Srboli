# screens/notebook_screen.py - a notebook (pages) and a diary (one text per day),
# side by side as two tabs. Both save by themselves.
import datetime

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from app_data import get_data_dir
from core import notes_core as core
from core import theme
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

        self.pages = Spinner(font_size=sp(13))
        self.pages.bind(text=lambda w, v: self._page_picked(v))
        new = _button("New page", self.new_page, size_hint_x=None, width=dp(100))
        delete = _button("Delete", self.ask_delete, size_hint_x=None, width=dp(80))
        self.notes_top = _row(self.pages, new, delete)
        self.title_box = TextInput(hint_text="Title", multiline=False, font_size=sp(15),
                                   size_hint_y=None, height=dp(40))

        self.day_label = Label(font_size=sp(15))
        self.diary_top = _row(
            _button("<", lambda: self.go_day(-1), size_hint_x=None, width=dp(48)),
            self.day_label,
            _button(">", lambda: self.go_day(1), size_hint_x=None, width=dp(48)),
            _button("Today", self.go_today, size_hint_x=None, width=dp(80)))

        self.head = BoxLayout(orientation="vertical", size_hint_y=None,
                              spacing=theme.PAD["s"])
        self.head.bind(minimum_height=self.head.setter("height"))
        self.body.add_widget(self.head)
        self.text = TextInput(font_size=sp(15))
        self.body.add_widget(self.text)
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
            current = self.store.notes.index(self.note) if self.note in self.store.notes else 0
            self.store.load()       # a restored backup may have changed the files
            self.note = self.store.notes[current] if current < len(self.store.notes) else None
            self.show(self.mode)

    # -- what is shown -------------------------------------------------------
    def show(self, mode):
        self.save()
        self.mode = mode
        for key, b in self.tabs.items():
            b.background_color = theme.ACCENT if key == mode else theme.button_colour()
        self.head.clear_widgets()
        if mode == "notes":
            self.head.add_widget(self.notes_top)
            self.head.add_widget(self.title_box)
            if self.note is None:
                self.note = self.store.notes[0] if self.store.notes else self.store.new_note()
            self._list_pages()
            self._fill(self.note.get("title", ""), self.note.get("text", ""), "Write here")
        else:
            self.head.add_widget(self.diary_top)
            date = datetime.date.fromisoformat(self.day)
            self.day_label.text = date.strftime("%a %d %b %Y")
            self._fill("", self.store.diary.get(self.day, ""), "How was the day?")

    def _fill(self, title, text, hint):
        self._loading = True
        self.title_box.text, self.text.text = title, text
        self.text.hint_text = hint
        self._loading = False

    def _labels(self):
        return [f"{i}. {core.note_name(n)}" for i, n in enumerate(self.store.notes, 1)]

    def _list_pages(self):
        labels = self._labels()
        was, self._loading = self._loading, True
        self.pages.values = labels
        if self.note in self.store.notes:
            self.pages.text = labels[self.store.notes.index(self.note)]
        self._loading = was

    def _page_picked(self, label):
        if self._loading or label not in self.pages.values:
            return
        index = self.pages.values.index(label)
        self.save()
        self.note = self.store.notes[index]
        self.show("notes")

    def new_page(self):
        self.save()
        self.note = self.store.new_note()
        self.show("notes")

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
        self.store.delete_note(self.note)
        self.note = None
        self.show("notes")

    def go_day(self, days):
        self.save()
        self.day = core.shift_day(self.day, days)
        self.show("diary")

    def go_today(self):
        self.save()
        self.day = datetime.date.today().isoformat()
        self.show("diary")
