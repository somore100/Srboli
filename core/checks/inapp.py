# core/checks/inapp.py - the start-up speed and cramped-screen checks inside the running app,
# for phones: they can't start a second copy of the app. It goes through the tools one by one
# over a cover that takes all touches, building a SECOND copy of each against an empty
# throw-away data folder, so nothing of the user's is read or written by those copies.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib
import shutil
import tempfile
import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager

import app_data
from core import theme
from core.checks import layout, runner
from screens.registry import LABELS, SCREENS

from screens.registry import not_here

SETTLE = 0.3            # for a screen to lay itself out before it is looked at


class _Cover(FloatLayout):
    """Opaque, and nothing under it can be touched while the walk runs."""

    def __init__(self, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            Color(*theme.BG)
            back = Rectangle()
        self.bind(pos=lambda w, v: setattr(back, "pos", v), size=lambda w, v: setattr(back, "size", v))

    def on_touch_down(self, touch):
        super().on_touch_down(touch)
        return True

    def on_touch_move(self, touch):
        super().on_touch_move(touch)
        return True

    def on_touch_up(self, touch):
        super().on_touch_up(touch)
        return True


def _startup_setting():
    """The Settings choice for when tools are built, in its own words."""
    try:
        from screens.settings_screen import STARTUP, load_settings
        cfg = load_settings()
        key = "all" if not cfg.get("lazy_load", True) else "quiet" if cfg.get("preload_bg") else "open"
        return STARTUP[key] + (" - this is what makes the app slow to open" if key == "all" else "")
    except Exception:
        return ""


class Walk:
    """kind: "speed" or "layout". done(report_text) is called on the app's thread."""

    def __init__(self, kind, done, screens=SCREENS, settle=SETTLE):
        self.kind, self.done, self.settle = kind, done, settle
        self.queue = [s for s in screens if not not_here(s[0])]   # what cannot run here is no fault
        self.total = len(self.queue)
        self.took, self.broken, self.found, self.seen = [], [], {}, 0
        self.running = False

    def start(self):
        self.running = True
        self.setting = _startup_setting()
        self.folder = tempfile.mkdtemp(prefix="srboli-test-")
        self.real_data = app_data._APP_DIR
        app_data._APP_DIR = self.folder
        self.cover = _Cover(size=Window.size, size_hint=(None, None))
        self.manager = ScreenManager(transition=NoTransition())
        self.manager.add_widget(Screen(name="_blank"))
        self.cover.add_widget(self.manager)
        self.stop_btn = Button(text="Stop", size_hint=(1, None), height=dp(40), font_size=sp(13),
                               pos_hint={"x": 0, "y": 0})
        self.stop_btn.bind(on_release=lambda *a: self.stop())
        self.cover.add_widget(self.stop_btn)
        Window.add_widget(self.cover)
        Clock.schedule_once(self._build, 0.1)

    def stop(self):
        self.queue = []

    def _build(self, dt):
        if not self.queue:
            return self._finish()
        route, module, cls = self.queue.pop(0)
        self.seen += 1
        self.stop_btn.text = f"Stop  -  {self.seen} of {self.total}: {LABELS.get(route, route)}"
        try:
            start = time.perf_counter()
            screen = getattr(importlib.import_module(module), cls)(name=route)
            self.took.append(((time.perf_counter() - start) * 1000, route))
            self.manager.add_widget(screen)
            self.manager.current = route
        except Exception as e:
            self.broken.append(f"{LABELS.get(route, route)} did not build: {e}")
            Clock.schedule_once(self._build, 0.05)
            return
        Clock.schedule_once(lambda dt: self._look(route, screen), self.settle)

    def _look(self, route, screen):
        size = (int(Window.width), int(Window.height))
        try:
            if self.kind == "layout":
                self.found[(route, size)] = layout.inspect(screen, size)
            for w in screen.walk():                 # a box that took the keyboard gives it back
                if getattr(w, "focus", False):
                    w.focus = False
            self.manager.current = "_blank"         # on_leave stops its timers
            self.manager.remove_widget(screen)
        except Exception as e:
            self.broken.append(f"{LABELS.get(route, route)}: {e}")
        Clock.schedule_once(self._build, 0.05)

    def _finish(self):
        Window.remove_widget(self.cover)
        stopped = self.seen < self.total
        if self.kind == "speed":
            text = runner.speed_report(self.took, self.broken, self.setting)
        else:
            size = (int(Window.width), int(Window.height))
            text = runner.layout_text(self.found, size)
            text += "".join(b + "\n" for b in self.broken)
        if stopped:
            text = f"Stopped after {self.seen} of {self.total} tools.\n" + text

        def restore(dt):                            # after any late save of those copies
            app_data._APP_DIR = self.real_data
            shutil.rmtree(self.folder, ignore_errors=True)
            self.running = False
            self.done(text)
        Clock.schedule_once(restore, 1.5 if self.settle >= SETTLE else 0.2)
