# screens/tests_screen.py - the Tests page: one tool or all of them, how long tools take to
# build, and whether anything is cramped at this window size (core/checks).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import checks
from screens.registry import LABELS, SCREENS, not_here
from screens.scaffold import ToolScreen


class TestsScreen(ToolScreen):
    title = "Tests"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.worker = None
        self.walk = None
        self.in_app = "ANDROID_ARGUMENT" in os.environ     # no second copy of the app there
        self.report = ""
        top = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        for text, fn in (("Run all tools", lambda: self.run_tools()),
                         ("Start-up speed", self.run_speed),
                         ("Cramped screens", self.run_layout)):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda w, f=fn: f())
            top.add_widget(b)
        self.body.add_widget(top)
        self.output = TextInput(readonly=True, font_size=sp(11), size_hint_y=None, height=dp(190),
                                text="Tests work on throw-away files, never on yours.\n"
                                     "Pick one tool below, or a button above.")
        self.body.add_widget(self.output)
        copy = Button(text="Copy the result", size_hint_y=None, height=dp(34), font_size=sp(12))
        copy.bind(on_release=lambda *a: Clipboard.copy(self.report or self.output.text))
        self.body.add_widget(copy)
        self.apply_btn = Button(text="", size_hint_y=None, height=0, opacity=0, disabled=True,
                                font_size=sp(12))
        self.apply_btn.bind(on_release=lambda *a: self.apply_startup())
        self.body.add_widget(self.apply_btn)
        grid = GridLayout(cols=1, size_hint_y=None, spacing=dp(4))
        grid.bind(minimum_height=grid.setter("height"))
        self.buttons = {}
        for route, _module, _cls in SCREENS:
            if not_here(route):
                continue
            b = Button(text=LABELS.get(route, route), size_hint_y=None, height=dp(36), font_size=sp(12))
            b.bind(on_release=lambda w, r=route: self.run_tools(r))
            self.buttons[route] = b
            grid.add_widget(b)
        sv = ScrollView(do_scroll_x=False)
        sv.add_widget(grid)
        self.body.add_widget(sv)

    def _start(self, saying, job, done=None):
        if self._busy():
            return False
        self.output.text = saying

        def run():
            try:
                text = job()
            except Exception as e:
                text = f"The test could not run: {e}"

            def show(dt):
                self.report = text
                lines = text.strip().splitlines()
                # what went wrong or was skipped; passes only as a number
                if len(lines) > 6:
                    lines = [l for l in lines if not l.startswith("PASS")]
                self.output.text = "\n".join(lines)
                if done:
                    done(text)
            Clock.schedule_once(show)

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()
        return True

    def _busy(self):
        return bool((self.worker and self.worker.is_alive()) or (self.walk and self.walk.running))

    def _walk(self, kind, saying):
        """Speed and layout on a phone: tool by tool inside this app."""
        if self._busy():
            return False
        from core.checks.inapp import Walk
        self.output.text = saying

        def done(text):
            self.report = text
            self.output.text = text.strip()
            self.offer_startup(text)
        self.walk = Walk(kind, done)
        self.walk.start()
        return True

    def run_tools(self, only=None):
        def mark(text):
            for line in text.splitlines():
                state, _, rest = line.partition("  ")
                route = rest.split(":", 1)[0]
                if route in self.buttons and state in ("PASS", "FAIL", "SKIP"):
                    b = self.buttons[route]
                    b.text = f"{LABELS.get(route, route)}   -   {state.lower()}"
                    b.background_color = {"PASS": (0.2, 0.55, 0.25, 1), "FAIL": (0.65, 0.22, 0.22, 1),
                                          "SKIP": (0.45, 0.4, 0.2, 1)}[state]
        name = LABELS.get(only, only) if only else "every tool"
        return self._start(f"Testing {name}...", lambda: checks.run_app(only=only), mark)

    STARTUP_MARK = "Best start-up setting for this device: "

    def offer_startup(self, text):
        """After a speed test: a button that applies the setting the test recommends."""
        from screens.settings_screen import STARTUP
        self.best = next((k for k, words in STARTUP.items() if self.STARTUP_MARK + words in text), None)
        show = bool(self.best)
        self.apply_btn.text = "Use that setting (takes effect after a restart)" if show else ""
        self.apply_btn.height = dp(34) if show else 0
        self.apply_btn.opacity = 1 if show else 0
        self.apply_btn.disabled = not show

    def apply_startup(self):
        from screens.settings_screen import load_settings, save_settings
        if not getattr(self, "best", None):
            return
        cfg = load_settings()
        cfg["lazy_load"] = self.best != "all"
        cfg["preload_bg"] = self.best == "quiet"
        save_settings(cfg)
        self.apply_btn.text, self.apply_btn.disabled = "Saved. Restart Srboli to apply.", True

    def run_speed(self):
        if self.in_app:
            return self._walk("speed", "Building every tool once and timing it...")
        return self._start("Building every tool once and timing it...",
                           lambda: checks.run_app(kind="speed"), self.offer_startup)

    def run_layout(self):
        if self.in_app:
            return self._walk("layout", "Going through every screen...")
        size = f"{int(Window.width)}x{int(Window.height)}"
        return self._start(f"Looking at every screen at {size}...",
                           lambda: checks.run_app(kind="layout", size=size))
