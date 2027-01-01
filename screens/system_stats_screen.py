# screens/system_stats_screen.py
# System Stats — CPU/RAM/Disk/GPU text, temperatures and fans, live FPS & Ping graphs
# Overlay: real separate window via subprocess (doesn't freeze main app)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import sys, os, re, time, json, subprocess, threading, collections

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.scrollview import ScrollView
from kivy.uix.checkbox import CheckBox
from kivy.graphics import Color, Line, Rectangle
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    # Android: psutil can't be installed (no recipe). Fall back to a small
    # /proc-based stand-in with the same calls.
    try:
        from core import psutil_lite as psutil
        HAS_PSUTIL = True
    except Exception:
        HAS_PSUTIL = False

from screens.sys_info import gpu_info_lines as _gpu_info_lines, do_ping as _do_ping
from core import stats_overlay
from core import network_core
from screens.sensors_view import SensorsView

HISTORY = 60
PING_HOST_DEFAULT = "8.8.8.8"


class GraphWidget(BoxLayout):
    def __init__(self, label="", unit="", max_val=100.0,
                 color=(0.3, 0.8, 0.4), **kw):
        super().__init__(orientation="vertical", **kw)
        self.max_val = max_val
        self.unit    = unit
        self.color   = color
        self._history = collections.deque([0.0] * HISTORY, maxlen=HISTORY)
        self._points  = None

        hdr = BoxLayout(size_hint_y=None, height=dp(22))
        self._title_lbl = Label(text=label, font_size=sp(12), halign="left",
                                size_hint_x=0.6)
        self._val_lbl   = Label(text="--",  font_size=sp(12), halign="right",
                                size_hint_x=0.4)
        hdr.add_widget(self._title_lbl)
        hdr.add_widget(self._val_lbl)
        self.add_widget(hdr)

        self._ga = BoxLayout()
        self._ga.bind(pos=self._redraw, size=self._redraw)
        self.add_widget(self._ga)

    def push(self, value, label_override=None):
        self._history.append(float(value))
        self._val_lbl.text = (label_override if label_override is not None
                              else f"{value:.1f} {self.unit}")
        self._redraw()

    def show(self, points, text):
        """Draw a history kept elsewhere: (place from 0 to 1, value) pairs."""
        self._points = points
        self._val_lbl.text = text
        self._redraw()

    def _redraw(self, *a):
        ga = self._ga
        ga.canvas.clear()
        w, h = ga.width, ga.height
        if w < 2 or h < 2:
            return
        places = self._points
        if places is None:
            vals = list(self._history)
            places = [(i / max(len(vals) - 1, 1), v) for i, v in enumerate(vals)]
        with ga.canvas:
            Color(0.12, 0.12, 0.14, 1)
            Rectangle(pos=ga.pos, size=(w, h))
            Color(0.25, 0.25, 0.28, 1)
            for pct in (0.25, 0.50, 0.75):
                y = ga.y + h * pct
                Line(points=[ga.x, y, ga.x + w, y], width=0.8)
            Color(*self.color, 1)
            pts = []
            for place, v in places:
                pts += [ga.x + place*w,
                        ga.y + (min(v, self.max_val)/self.max_val)*h]
            if len(pts) >= 4:
                Line(points=pts, width=1.4)


class SystemStatsScreen(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._ping_host           = PING_HOST_DEFAULT
        self._ping_thread_running = False
        self._ping_lock           = threading.Lock()
        self._last_ping           = [-1.0]
        self._fps_ref             = [0.0]
        self._frame_times         = collections.deque(maxlen=30)
        self._update_ev           = None
        self._overlay_proc        = None   # subprocess for overlay window
        self._overlay_log_path    = None   # set at launch time

        root = BoxLayout(orientation="vertical", padding=6, spacing=6)
        # Back (and the Pin button next to it) at the top, as on the other screens
        bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        back = Button(text="< Back", size_hint_x=None, width=dp(84))
        back.bind(on_release=self._go_back)
        bar.add_widget(back)
        title = Label(text="[b]System Stats[/b]", markup=True, halign="left", valign="middle")
        title.bind(size=lambda w, v: setattr(w, "text_size", v))
        bar.add_widget(title)
        root.add_widget(bar)
        self.tabs = TabbedPanel(do_default_tab=False, tab_height=dp(40))
        self.tabs.add_widget(self._build_system_tab())
        self.tabs.add_widget(self._build_sensors_tab())
        self.tabs.add_widget(self._build_graphs_tab())
        self.tabs.add_widget(self._build_network_tab())
        self.tabs.add_widget(self._build_overlay_tab())
        self.tabs.bind(width=lambda w, v: setattr(w, "tab_width", (v - dp(8)) / 5))
        root.add_widget(self.tabs)

        self.add_widget(root)

    # ── System tab ────────────────────────────────────────────────────────
    def _build_system_tab(self):
        tab = TabbedPanelItem(text="System")
        sv = ScrollView()
        self._sys_grid = GridLayout(cols=1, spacing=4,
                                    size_hint_y=None, padding=8)
        self._sys_grid.bind(minimum_height=self._sys_grid.setter("height"))
        sv.add_widget(self._sys_grid)
        self._sys_labels = {}
        for key, title in [("cpu","CPU"),("ram","RAM"),
                            ("disk","Disk"),("gpu","GPU"),("net","Network")]:
            self._sys_grid.add_widget(
                Label(text=f"[b]-- {title} --[/b]", markup=True,
                      size_hint_y=None, height=dp(26), font_size=sp(14)))
            lbl = Label(text="...", size_hint_y=None, height=dp(80),
                        markup=True, halign="left", valign="top", font_size=sp(13))
            lbl.bind(size=lbl.setter("text_size"))
            self._sys_labels[key] = lbl
            self._sys_grid.add_widget(lbl)
        tab.add_widget(sv)
        return tab

    # ── Sensors tab ───────────────────────────────────────────────────────
    def _build_sensors_tab(self):
        tab = TabbedPanelItem(text="Sensors")
        self.sensors_view = SensorsView(GraphWidget)
        tab.add_widget(self.sensors_view)
        return tab

    # ── Graphs tab ────────────────────────────────────────────────────────
    def _build_graphs_tab(self):
        tab = TabbedPanelItem(text="Live Graphs")
        layout = BoxLayout(orientation="vertical", padding=8, spacing=8)
        layout.add_widget(Label(text="[b]Kivy FPS[/b]", markup=True,
                                size_hint_y=None, height=dp(22), font_size=sp(14)))
        self._fps_graph = GraphWidget(label="FPS", unit="fps",
                                      max_val=120.0, color=(0.25, 0.70, 1.0),
                                      size_hint_y=0.35)
        layout.add_widget(self._fps_graph)

        pr = BoxLayout(size_hint_y=None, height=dp(36), spacing=8)
        pr.add_widget(Label(text="[b]Ping[/b] host:", markup=True,
                            size_hint_x=None, width=dp(100), font_size=sp(13)))
        self._ping_input = TextInput(text=PING_HOST_DEFAULT,
                                     multiline=False, font_size=sp(13),
                                     size_hint_x=0.5)
        apply_btn = Button(text="Apply", size_hint_x=None, width=dp(70))
        apply_btn.bind(on_release=self._apply_ping)
        pr.add_widget(self._ping_input)
        pr.add_widget(apply_btn)
        layout.add_widget(pr)

        self._ping_graph = GraphWidget(label="Ping", unit="ms",
                                       max_val=300.0, color=(1.0, 0.65, 0.10),
                                       size_hint_y=0.35)
        layout.add_widget(self._ping_graph)
        tab.add_widget(layout)
        return tab

    # ── Network tab ───────────────────────────────────────────────────────
    def _build_network_tab(self):
        tab = TabbedPanelItem(text="Network")
        layout = BoxLayout(orientation="vertical", padding=8, spacing=6)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.net_host = TextInput(hint_text="site, e.g. example.com", multiline=False,
                                  font_size=sp(13))
        self.net_port = TextInput(text="443", hint_text="port", multiline=False,
                                  font_size=sp(13), size_hint_x=None, width=dp(70),
                                  input_filter="int")
        row.add_widget(self.net_host)
        row.add_widget(self.net_port)
        layout.add_widget(row)
        buttons = GridLayout(cols=2, size_hint_y=None, height=dp(86), spacing=dp(6))
        for text, fn in (("My addresses", lambda: network_core.my_addresses()),
                         ("Look up the name", lambda: network_core.lookup(self.net_host.text)),
                         ("Connect to the port", lambda: network_core.connect(
                             self.net_host.text, self.net_port.text)),
                         ("Check the web page", lambda: network_core.web(self.net_host.text))):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=lambda i, f=fn: self.run_network(f))
            buttons.add_widget(b)
        layout.add_widget(buttons)
        self.net_out = TextInput(readonly=True, font_size=sp(13),
                                 hint_text="Results appear here. Nothing is sent until "
                                           "you press a button.")
        layout.add_widget(self.net_out)
        copy = Button(text="Copy results", size_hint_y=None, height=dp(40), font_size=sp(12))
        copy.bind(on_release=lambda *a: self.net_out.text and Clipboard.copy(self.net_out.text))
        layout.add_widget(copy)
        tab.add_widget(layout)
        return tab

    def run_network(self, check):
        """Run one check off the UI thread; the newest result goes on top."""
        earlier = self.net_out.text
        self.net_out.text = "Checking..." + ("\n\n" + earlier if earlier else "")

        def work():
            try:
                text = check()
            except ValueError as e:
                text = str(e)
            except Exception as e:
                text = f"The check failed: {e}"

            def done(dt):
                rest = self.net_out.text.replace("Checking...", "", 1).lstrip("\n")
                self.net_out.text = (text + ("\n\n" + rest if rest else ""))[:6000]
                self.net_out.cursor = (0, 0)
            Clock.schedule_once(done)

        threading.Thread(target=work, daemon=True).start()

    # ── Overlay tab ───────────────────────────────────────────────────────
    def _build_overlay_tab(self):
        tab = TabbedPanelItem(text="Overlay")
        layout = BoxLayout(orientation="vertical", padding=10, spacing=8)

        layout.add_widget(Label(
            text="[b]Mini Stats Overlay[/b]", markup=True,
            size_hint_y=None, height=dp(30), font_size=sp(16)))
        layout.add_widget(Label(
            text=("Opens a small always-on-top window that stays visible\n"
                  "even when Srboli is minimised.\n"
                  "Close it by closing that window directly."),
            size_hint_y=None, height=dp(56), font_size=sp(12), halign="left"))

        self._overlay_btn = Button(
            text="Open Overlay Window", size_hint_y=None, height=dp(52),
            font_size=sp(15), background_color=(0.2, 0.55, 0.2, 1))
        self._overlay_btn.bind(on_release=self._toggle_overlay)
        layout.add_widget(self._overlay_btn)

        self._overlay_status = Label(
            text="Overlay: not running", font_size=sp(12),
            size_hint_y=None, height=dp(26), color=(0.6, 0.8, 1, 1))
        layout.add_widget(self._overlay_status)

        layout.add_widget(Label(
            text="Note: the overlay is a separate process.\n"
                 "You can move, resize, and minimise it independently.",
            font_size=sp(11), size_hint_y=None, height=dp(40),
            halign="left", color=(0.6, 0.6, 0.6, 1)))

        fps_note = Label(
            text="FPS in the overlay is the overlay window's own render "
                 "rate, not this app's - it's a separate lightweight "
                 "process, so treat it as a rough reference, not an exact "
                 "measurement of Srboli's main-window framerate.",
            font_size=sp(11), size_hint_y=None, height=dp(56),
            halign="left", valign="top", color=(0.75, 0.6, 0.3, 1))
        fps_note.bind(size=fps_note.setter("text_size"))
        layout.add_widget(fps_note)

        tab.add_widget(layout)
        return tab

    def _toggle_overlay(self, *a):
        if self._overlay_proc and self._overlay_proc.poll() is None:
            self._overlay_proc.terminate()
            self._overlay_proc = None
            self._overlay_btn.text    = "Open Overlay Window"
            self._overlay_status.text = "Overlay: closed"
            return

        # Use a log file so we can read errors if it crashes
        # in the user's data folder: the program's own folder is read-only in a
        # packed build (AppImage), which made the launch fail
        import app_data
        log_path = os.path.join(app_data.subdir("logs"), "overlay_log.txt")
        self._overlay_log_path = log_path
        try:
            with open(log_path, "w") as log_f:
                self._overlay_proc = subprocess.Popen(
                    stats_overlay.command(),
                    stdout=log_f, stderr=log_f,
                    start_new_session=True)  # fully detach from parent

            self._overlay_btn.text    = "Close Overlay Window"
            self._overlay_status.text = f"Overlay launched (PID {self._overlay_proc.pid})"

            # Check after 2s if it's still running
            Clock.schedule_once(self._check_overlay_startup, 2.0)
        except Exception as e:
            self._overlay_status.text = f"Launch error: {e}"

        Clock.schedule_interval(self._check_overlay, 3.0)

    def _check_overlay_startup(self, dt):
        """Check 2s after launch if overlay crashed and show log."""
        if self._overlay_proc and self._overlay_proc.poll() is not None:
            # read from the same folder the log was actually written to
            # (next to whichever _overlay_app.py copy we launched — this
            # used to be hardcoded to the root folder, which silently
            # missed the log whenever _overlay_app.py was found in screens/)
            log_path = self._overlay_log_path
            try:
                with open(os.path.abspath(log_path), encoding="utf-8",
                          errors="replace") as f:
                    lines = [x.strip() for x in f.read()[-3000:].splitlines() if x.strip()]
            except OSError:
                lines = []
            # the line that says what went wrong, not whatever happened to be printed last
            why = next((x for x in reversed(lines) if "Error" in x or "ERROR" in x),
                       lines[-1] if lines else "it left no log")
            self._overlay_status.text = f"Overlay crashed: {why[:160]}"
            self._overlay_proc = None
            self._overlay_btn.text = "Open Overlay Window"

    def _check_overlay(self, dt):
        if self._overlay_proc and self._overlay_proc.poll() is not None:
            self._overlay_proc = None
            self._overlay_btn.text    = "Open Overlay Window"
            self._overlay_status.text = "Overlay: closed"
            return False  # unschedule

    # ── lifecycle ─────────────────────────────────────────────────────────
    def on_enter(self, *a):
        self._update_ev = Clock.schedule_interval(self._tick, 1.0)
        self._start_ping_thread()
        Clock.schedule_interval(self._fps_tick, 1/30)
        self.sensors_view.start()      # history is kept while this screen is open

    def on_leave(self, *a):
        if self._update_ev:
            self._update_ev.cancel()
            self._update_ev = None
        self._ping_thread_running = False
        Clock.unschedule(self._fps_tick)
        self.sensors_view.stop()

    def _fps_tick(self, dt):
        self._frame_times.append(time.monotonic())

    def _tick(self, dt):
        self._update_system()
        times = list(self._frame_times)
        if len(times) >= 2:
            elapsed = times[-1] - times[0]
            fps = (len(times)-1)/elapsed if elapsed > 0 else 0.0
        else:
            fps = 0.0
        self._fps_ref[0] = fps
        self._fps_graph.push(fps)
        with self._ping_lock:
            ms = self._last_ping[0]
        if ms < 0:
            self._ping_graph.push(0, label_override="timeout")
        else:
            self._ping_graph.push(min(ms, 300), label_override=f"{ms:.1f} ms")

    def _start_ping_thread(self):
        if self._ping_thread_running:
            return
        self._ping_thread_running = True
        def _loop():
            while self._ping_thread_running:
                ms = _do_ping(self._ping_host)
                with self._ping_lock:
                    self._last_ping[0] = ms
                time.sleep(2.0)
        threading.Thread(target=_loop, daemon=True).start()

    def _apply_ping(self, *a):
        h = self._ping_input.text.strip()
        if h:
            self._ping_host = h
            self._ping_thread_running = False
            time.sleep(0.1)
            self._start_ping_thread()

    def _update_system(self):
        if not HAS_PSUTIL:
            for lbl in self._sys_labels.values():
                lbl.text = ("psutil not installed\n"
                           "(desktop: python3 -m pip install psutil)")
            return
        try:
            freq = psutil.cpu_freq()
            freq_str = f"{freq.current:.0f} MHz" if freq else "N/A"
            per = psutil.cpu_percent(percpu=True)
            cores = "  ".join(f"C{i}:{p:.0f}%" for i,p in enumerate(per))
            self._sys_labels["cpu"].text = (
                f"Usage: {psutil.cpu_percent():.1f}%\n"
                f"Freq:  {freq_str}\n"
                f"Cores ({psutil.cpu_count()}): {cores}")
            self._sys_labels["cpu"].height = dp(90)
        except Exception as e:
            self._sys_labels["cpu"].text = self._cpu_fallback(e)
            self._sys_labels["cpu"].height = dp(90)
        try:
            vm = psutil.virtual_memory()
            sw = psutil.swap_memory()
            self._sys_labels["ram"].text = (
                f"Used:  {vm.used/1e9:.2f}/{vm.total/1e9:.2f} GB ({vm.percent:.1f}%)\n"
                f"Free:  {vm.available/1e9:.2f} GB\n"
                f"Swap:  {sw.used/1e9:.2f}/{sw.total/1e9:.2f} GB")
        except Exception as e:
            self._sys_labels["ram"].text = f"Error: {e}"
        try:
            lines, seen = [], set()
            for part in psutil.disk_partitions(all=False):
                try:
                    u = psutil.disk_usage(part.mountpoint)
                    if (u.total, u.used) in seen:     # same storage under two names
                        continue
                    seen.add((u.total, u.used))
                    lines.append(f"{part.mountpoint}: "
                                 f"{u.used/1e9:.1f}/{u.total/1e9:.1f} GB "
                                 f"({u.percent:.0f}%)")
                except PermissionError:
                    pass
            self._sys_labels["disk"].text = "\n".join(lines) or "--"
            self._sys_labels["disk"].height = dp(max(60, len(lines)*22))
        except Exception as e:
            self._sys_labels["disk"].text = f"Error: {e}"
        try:
            gpu_lines = _gpu_info_lines()
            self._sys_labels["gpu"].text = "\n".join(gpu_lines)
            self._sys_labels["gpu"].height = dp(max(60, len(gpu_lines)*22))
        except Exception as e:
            self._sys_labels["gpu"].text = f"Error: {e}"
        try:
            net = psutil.net_io_counters()
            with self._ping_lock:
                ms = self._last_ping[0]
            ps = f"{ms:.1f} ms" if ms >= 0 else "timeout"
            self._sys_labels["net"].text = (
                f"Sent:  {net.bytes_sent/1e6:.1f} MB\n"
                f"Recv:  {net.bytes_recv/1e6:.1f} MB\n"
                f"Ping ({self._ping_host}): {ps}")
        except Exception as e:
            self._sys_labels["net"].text = f"Error: {e}"

    @staticmethod
    def _cpu_fallback(err):
        """Android 8+ closes /proc/stat to apps, so the whole-system load cannot be read.
        Show what can be: this app's own use, core count and (if readable) frequency."""
        lines = ["System-wide load is hidden by Android."]
        try:
            own = getattr(psutil, "process_cpu_percent", None)
            if own:
                lines.append(f"Srboli itself: {own():.1f}%")
            freq = psutil.cpu_freq()
            lines.append(f"Cores: {psutil.cpu_count()}"
                         + (f"   Freq: {freq.current:.0f} MHz" if freq else ""))
        except Exception:
            lines.append(f"({err})")
        return "\n".join(lines)

    def _go_back(self, *a):
        if self.manager:
            self.manager.current = "dashboard"
