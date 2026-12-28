# screens/calendar_screen.py - a month at a time, with short entries per day.
# Reminders due on a day are listed too; alarms are the Reminders tool's job.
import calendar
import datetime

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from app_data import get_data_dir
from core import notes_core as core
from core import reminders_core
from core import theme
from screens.scaffold import ToolScreen


def _button(text, fn, **kw):
    kw.setdefault("font_size", sp(14))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: fn())
    return b


def reminders_on(day, reminders=None):
    """Titles of the reminders set for that date (repeats are not worked out)."""
    if reminders is None:
        reminders = reminders_core.load_reminders()
    return [r.get("title", "") for r in reminders
            if str(r.get("due") or "").startswith(day)]


class CalendarScreen(ToolScreen):
    title = "Calendar"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.store = core.Store(get_data_dir())
        today = datetime.date.today()
        self.day = today.isoformat()
        self.year, self.month = today.year, today.month

        top = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        top.add_widget(_button("<", lambda: self.go_month(-1), size_hint_x=None, width=dp(48)))
        self.month_label = Label(font_size=sp(16))
        top.add_widget(self.month_label)
        top.add_widget(_button(">", lambda: self.go_month(1), size_hint_x=None, width=dp(48)))
        top.add_widget(_button("Today", self.go_today, size_hint_x=None, width=dp(80)))
        self.body.add_widget(top)

        self.grid = GridLayout(cols=7, size_hint_y=None, height=dp(262), spacing=dp(2))
        self.body.add_widget(self.grid)

        self.day_label = Label(size_hint_y=None, height=dp(28), font_size=sp(14))
        self.body.add_widget(self.day_label)
        add = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.entry = TextInput(hint_text="Add to this day", multiline=False,
                               font_size=sp(14))
        self.entry.bind(on_text_validate=lambda *a: self.add())
        add.add_widget(self.entry)
        add.add_widget(_button("Add", self.add, size_hint_x=None, width=dp(72)))
        self.body.add_widget(add)

        scroll = ScrollView(do_scroll_x=False)
        self.entries = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.entries.bind(minimum_height=self.entries.setter("height"))
        scroll.add_widget(self.entries)
        self.body.add_widget(scroll)
        self.refresh()

    def on_pre_enter(self, *a):
        self.store.load()
        self.refresh()

    def go_month(self, step):
        self.year, self.month = core.shift_month(self.year, self.month, step)
        self.refresh()

    def go_today(self):
        today = datetime.date.today()
        self.year, self.month = today.year, today.month
        self.pick(today.isoformat())

    def pick(self, day):
        self.day = day
        self.refresh()

    def add(self):
        self.store.add_event(self.day, self.entry.text)
        self.entry.text = ""
        self.refresh()

    def remove(self, index):
        self.store.delete_event(self.day, index)
        self.refresh()

    def refresh(self):
        self.month_label.text = f"{calendar.month_name[self.month]} {self.year}"
        reminders = reminders_core.load_reminders()
        today = datetime.date.today().isoformat()
        self.grid.clear_widgets()
        for name in ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"):
            self.grid.add_widget(Label(text=name, font_size=sp(12), color=theme.MUTED))
        weeks = calendar.monthcalendar(self.year, self.month)
        for week in weeks + [[0] * 7] * (6 - len(weeks)):
            for number in week:
                if not number:
                    self.grid.add_widget(Label())
                    continue
                day = datetime.date(self.year, self.month, number).isoformat()
                busy = day in self.store.events or reminders_on(day, reminders)
                b = _button(f"{number} •" if busy else str(number),
                            lambda d=day: self.pick(d))
                if day == self.day:
                    b.background_color = theme.ACCENT
                if day == today:
                    b.bold = True
                    b.text = f"[u]{b.text}[/u]"
                    b.markup = True
                self.grid.add_widget(b)

        date = datetime.date.fromisoformat(self.day)
        self.day_label.text = date.strftime("%A %d %B %Y")
        self.entries.clear_widgets()

        def line(text, delete=None):
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=theme.PAD["s"])
            label = Label(text=text, font_size=sp(13), halign="left", valign="middle",
                          shorten=True)
            label.bind(size=lambda w, v: setattr(w, "text_size", v))
            row.add_widget(label)
            if delete is not None:
                row.add_widget(_button("Delete", lambda: self.remove(delete),
                                       size_hint_x=None, width=dp(72), font_size=sp(12)))
            self.entries.add_widget(row)

        for title in reminders_on(self.day, reminders):
            line(f"Reminder: {title}")
        for i, text in enumerate(self.store.events.get(self.day, [])):
            line(text, i)
