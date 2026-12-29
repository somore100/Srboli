# screens/month_grid.py - a month as seven columns of days, shared by the Calendar
# and the diary. Days with something in them get a dot.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import calendar
import datetime

from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label

from core import theme


class MonthGrid(GridLayout):
    def __init__(self, on_pick, **kw):
        super().__init__(cols=7, size_hint_y=None, height=dp(262), spacing=dp(2), **kw)
        self.on_pick = on_pick

    def show(self, year, month, marked, selected):
        """`marked` and `selected` are "YYYY-MM-DD"."""
        today = datetime.date.today().isoformat()
        self.clear_widgets()
        for name in ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"):
            self.add_widget(Label(text=name, font_size=sp(12), color=theme.MUTED))
        weeks = calendar.monthcalendar(year, month)
        for week in weeks + [[0] * 7] * (6 - len(weeks)):
            for number in week:
                if not number:
                    self.add_widget(Label())
                    continue
                day = datetime.date(year, month, number).isoformat()
                text = f"{number} •" if day in marked else str(number)
                b = Button(text=f"[u][b]{text}[/b][/u]" if day == today else text,
                           markup=True, font_size=sp(14))
                if day == selected:
                    b.background_color = theme.ACCENT
                b.bind(on_release=lambda w, d=day: self.on_pick(d))
                self.add_widget(b)
