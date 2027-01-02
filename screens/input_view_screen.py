# screens/input_view_screen.py - Input Visualizer: choose what the corner panel shows (keys,
# mouse clicks, copied text), where it sits and how big it is, and start or stop it.
# The panel is its own process (core/input_app.py). Computers only.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner

from core import input_core as core
from core import theme
from core.sliders import number_label
from screens.scaffold import ToolScreen

OFF = (0.25, 0.25, 0.25, 1)
SWITCHES = (("keys", "Key presses"), ("mouse", "Mouse clicks"), ("clipboard", "Copied text"))
EXTRAS = (("modifiers", "Ctrl, Alt, Shift on their own"), ("hide_clipboard", "Hide what was copied"))


class InputViewScreen(ToolScreen):
    title = "Input Visualizer"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.cfg = core.load()
        column = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        column.bind(minimum_height=column.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(column)
        self.body.add_widget(scroll)

        def note(text, color=theme.MUTED):
            label = Label(text=text, font_size=sp(12), color=color, size_hint_y=None,
                          halign="left", valign="middle")
            label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                       texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
            column.add_widget(label)
            return label

        self.info = note("")
        self.run_btn = Button(size_hint_y=None, height=dp(46), font_size=sp(14))
        self.run_btn.bind(on_release=lambda *a: self.toggle_run())
        column.add_widget(self.run_btn)
        self.switches = {}

        def switch(key, label):
            b = Button(size_hint_y=None, height=dp(38), font_size=sp(13))
            b.bind(on_release=lambda *a: self.toggle(key))
            column.add_widget(b)
            self.switches[key] = (b, label)

        if core.experimental():
            switch("try_linux", "Try it on Linux anyway (experimental)")
        for key, label in SWITCHES + EXTRAS:
            switch(key, label)

        self.corner = Spinner(text=core.CORNERS[self.cfg["corner"]], values=list(core.CORNERS.values()),
                              size_hint_y=None, height=dp(38), font_size=sp(13))
        self.corner.bind(text=lambda *a: self._changed())
        column.add_widget(self.corner)

        self.sliders = {}
        for key, label, lo, hi, step, factor in (
                ("duration", "Seconds", 0.5, 10, 0.5, 1), ("scale", "Size %", 60, 220, 10, 1),
                ("opacity", "Solid %", 30, 100, 5, 100), ("lines", "Copied lines", 1, 8, 1, 1)):
            row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4))
            row.add_widget(Label(text=label, size_hint_x=None, width=dp(96), font_size=sp(12)))
            slider = Slider(min=lo, max=hi, step=step, value=self.cfg[key] * factor)
            slider.bind(value=lambda *a: self._changed())
            row.add_widget(slider)
            row.add_widget(number_label(slider, label))
            self.sliders[key] = (slider, factor)
            column.add_widget(row)
        note("Ctrl + Alt + P pauses and resumes the panel. Use it before typing a password: "
             "keys are shown as you press them. Nothing is saved or sent.", (1, 0.8, 0.4, 1))
        self.status = note("")
        self._sync()
        self._event = None

    def toggle(self, key):
        if key == "try_linux" and self.cfg[key] and core.is_running():
            core.stop()
        self.cfg[key] = not self.cfg[key]
        self._save()

    def _changed(self):
        self.cfg["corner"] = next((k for k, v in core.CORNERS.items() if v == self.corner.text), "bl")
        for key, (slider, factor) in self.sliders.items():
            self.cfg[key] = slider.value / factor if factor != 1 else slider.value
        self._save()

    def _save(self):
        self.cfg["quit"] = core.load()["quit"]
        self.cfg = core.clean(self.cfg)
        try:
            core.save(self.cfg)
        except OSError as e:
            self.status.text = f"Could not save: {e}"
        self._sync()

    def toggle_run(self):
        if core.is_running():
            core.stop()
            self.status.text = "Stopping..."
        else:
            self.status.text = core.start()[1]
        Clock.schedule_once(lambda dt: self._poll(), 1.5)

    def _sync(self):
        for key, (button, label) in self.switches.items():
            button.text = f"{label}: {'on' if self.cfg[key] else 'off'}"
            button.background_color = theme.ACCENT if self.cfg[key] else OFF
        if core.supported():
            self.info.text = ("A small panel in a corner shows what you press, click and copy, "
                              "for recordings, streams and teaching.")
        elif core.experimental():
            self.info.text = ("Experimental on Linux. With Wayland it only sees keys and clicks "
                              "in X11 windows (Srboli is one), not in native Wayland apps.")
        else:
            self.info.text = "The panel works on Windows for now (and Linux, experimentally)."
        self._poll()

    def _poll(self):
        if not core.usable(self.cfg):
            self.run_btn.disabled = True
            self.run_btn.text = "Switch the option below on first" if core.experimental() \
                else "Not available on this system"
            self.run_btn.background_color = OFF
            return
        running = core.is_running()
        self.run_btn.disabled = False
        self.run_btn.text = "Stop the panel" if running else "Start the panel"
        self.run_btn.background_color = theme.DANGER if running else theme.ACCENT
        if running and self.status.text in ("Stopping...", "Started."):
            self.status.text = ""

    def on_pre_enter(self, *a):
        self.cfg = core.load()
        self._sync()
        self._event = self._event or Clock.schedule_interval(lambda dt: self._poll(), 1.5)

    def on_leave(self, *a):
        if self._event:
            self._event.cancel()
            self._event = None
