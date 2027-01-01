# screens/sensors_view.py - the Sensors tab of System Stats: a few big readings first,
# every sensor and the settings behind Advanced. Only reads; changes nothing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import sys
import threading
import time

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner

import app_data
from core import sensors_core

ON_ANDROID = "android" in sys.modules or hasattr(sys, "getandroidapilevel")
KEY = "stats_sensors"
DEFAULTS = {"advanced": False, "minutes": 1, "every": 2, "fahrenheit": False}
MINUTES = {"1 minute": 1, "5 minutes": 5, "30 minutes": 30}
EVERY = {"every 1 s": 1, "every 2 s": 2, "every 5 s": 5}
GRAPHED = (("Processor", (1.0, 0.55, 0.2)), ("Graphics", (0.4, 0.8, 0.5)))


def _wrapped(text="", **kw):
    label = Label(text=text, markup=True, halign="left", valign="middle", size_hint_y=None, **kw)
    label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
               texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return label


class SensorsView(BoxLayout):
    def __init__(self, graph, **kw):
        """`graph` is System Stats' GraphWidget, so the graphs look like the others."""
        super().__init__(orientation="vertical", padding=dp(8), spacing=dp(6), **kw)
        self.settings = dict(DEFAULTS)
        try:
            self.settings.update(app_data._load_config().get(KEY) or {})
        except Exception:
            pass
        self.history = sensors_core.History()
        self.sensors, self._event, self._busy = [], None, False
        self.reader = sensors_core.read

        scroll = ScrollView()
        column = BoxLayout(orientation="vertical", spacing=dp(6), size_hint_y=None)
        column.bind(minimum_height=column.setter("height"))
        self.summary = _wrapped("Reading...", font_size=sp(18))
        column.add_widget(self.summary)
        self.graphs = {}
        for part, color in GRAPHED:
            g = graph(label=f"{part} temperature", max_val=100.0, color=color,
                      size_hint_y=None, height=dp(110))
            self.graphs[part] = g
        self.graph_box = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        self.graph_box.bind(minimum_height=self.graph_box.setter("height"))
        column.add_widget(self.graph_box)
        self.details = _wrapped(font_size=sp(13))
        column.add_widget(self.details)
        scroll.add_widget(column)
        self.add_widget(scroll)

        self.options = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.length = Spinner(values=list(MINUTES), font_size=sp(12))
        self.pace = Spinner(values=list(EVERY), font_size=sp(12))
        self.unit = Spinner(values=["°C", "°F"], font_size=sp(12), size_hint_x=0.5)
        self.length.text = next((k for k, v in MINUTES.items() if v == self.settings["minutes"]),
                                "1 minute")
        self.pace.text = next((k for k, v in EVERY.items() if v == self.settings["every"]),
                              "every 2 s")
        self.unit.text = "°F" if self.settings["fahrenheit"] else "°C"
        self.length.bind(text=lambda w, v: self.set("minutes", MINUTES[v]))
        self.pace.bind(text=lambda w, v: self.set("every", EVERY[v]))
        self.unit.bind(text=lambda w, v: self.set("fahrenheit", v == "°F"))
        for w in (self.length, self.pace, self.unit):
            self.options.add_widget(w)
        self.more = Button(size_hint_y=None, height=dp(42), font_size=sp(13))
        self.more.bind(on_release=lambda *a: self.set("advanced", not self.settings["advanced"]))
        self.add_widget(self.more)
        self._arrange()

    def set(self, name, value):
        self.settings[name] = value
        try:
            config = app_data._load_config()
            config[KEY] = self.settings
            app_data._save_config(config)
        except Exception as e:
            print(f"sensor settings: {e}")
        if name == "every" and self._event:
            self.stop()
            self.start()
        self._arrange()
        self.show()

    def _arrange(self):
        advanced = self.settings["advanced"]
        self.more.text = "Hide advanced" if advanced else "Advanced"
        if advanced and not self.options.parent:
            self.add_widget(self.options)       # under the button
        elif not advanced and self.options.parent:
            self.remove_widget(self.options)

    # -- reading -----------------------------------------------------------
    def start(self):
        if not self._event:
            self.read()
            self._event = Clock.schedule_interval(lambda dt: self.read(), self.settings["every"])

    def stop(self):
        if self._event:
            self._event.cancel()
            self._event = None

    def read(self):
        """Off the UI thread: asking a graphics card can take a while."""
        if self._busy:
            return
        self._busy = True

        def work():
            try:
                found = self.reader()
            except Exception as e:
                print(f"sensors: {e}")
                found = []
            Clock.schedule_once(lambda dt: self.got(found))

        threading.Thread(target=work, daemon=True).start()

    def got(self, found, now=None):
        self._busy = False
        self.sensors = found
        values = {s["id"]: s["value"] for s in found}
        for part, _ in GRAPHED:
            hot = sensors_core.hottest(found, part)
            if hot is not None:
                values[part] = hot
        self.history.add(time.monotonic() if now is None else now, values)
        self.show()

    # -- showing -----------------------------------------------------------
    def show(self):
        if not self.sensors:
            self.summary.text = ("Android does not share temperatures or fan speeds with apps."
                                 if ON_ANDROID else
                                 "This computer shares no temperatures or fan speeds with Srboli."
                                 + (" On Windows only NVIDIA cards can be read."
                                    if sys.platform.startswith("win") else ""))
            self.details.text = ""
            self.graph_box.clear_widgets()
            return
        f = self.settings["fahrenheit"]
        lines = []
        for part in ("Processor", "Graphics", "Disk"):
            hot = sensors_core.hottest(self.sensors, part)
            if hot is not None:
                lines.append(f"{part}:  [b]{sensors_core.degrees(hot, f)}[/b]  "
                             f"({sensors_core.word(hot)})")
        fan = sensors_core.fastest_fan(self.sensors)
        lines.append(f"Fan:  [b]{fan:.0f} rpm[/b]" if fan is not None
                     else "Fan speed: not reported by this computer")
        self.summary.text = "\n".join(lines)

        seconds = self.settings["minutes"] * 60
        for part, _ in GRAPHED:
            g = self.graphs[part]
            series = self.history.series(part, seconds)
            if series and not g.parent:
                self.graph_box.add_widget(g)
            if series:
                g.show(series, f"{sensors_core.degrees(series[-1][1], f)}, last {self.length.text}")
        self.details.text = self._every_sensor(f) if self.settings["advanced"] else ""

    def _every_sensor(self, f):
        rows = []
        for part in sensors_core.PARTS:
            mine = [s for s in self.sensors if s["part"] == part]
            if not mine:
                continue
            rows.append(f"\n[b]{part}[/b]")
            for s in mine:
                if s["kind"] == "fan":
                    say = lambda v: f"{v:.0f} rpm"
                else:
                    say = lambda v: sensors_core.degrees(v, f)
                limit = f", limit {say(s['limit'])}" if s["limit"] else ""
                name = f"{s['chip']} {s['label']}".replace("[", "(").replace("]", ")")
                rows.append(f"{name}:  {say(s['value'])}\n    lowest {say(self.history.low[s['id']])}, "
                            f"highest {say(self.history.high[s['id']])}{limit}")
        return "\n".join(rows)
