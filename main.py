# main.py — Srboli (version: core/version.py)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import sys, os
from core import audio_env as _audio_env
_audio_env.prefer_alsa(os.environ)          # before anything starts sound
# `main.py --open paint` starts on that tool (shortcuts from the Shortcut Creator use it).
# Stripped first of all, before anything can import Kivy: Kivy aborts on flags it doesn't know.
from core import launch_target as _lt
_OPEN_TARGET, sys.argv[:] = _lt.extract_open(sys.argv)
# files a file manager hands over ("Open with Srboli"), also before Kivy sees them
_OPEN_FILES, sys.argv[:] = _lt.extract_files(sys.argv)
# Helper modes (--cover, --cover-cmd, --daemon, --overlay) must not touch Kivy
# before their own dispatch below: Kivy parses sys.argv on import and aborts
# on flags it doesn't know. The boot log imports Kivy indirectly, so it only
# runs for a normal app start.
_HELPER_MODE = len(sys.argv) > 1 and sys.argv[1] in (
    "--cover", "--cover-cmd", "--daemon", "--overlay", "--cursor", "--input-view", "--selftest", "--functest", "--cli", "--mcp")
# One copy at a time on a computer: two would race on the same files. A second one passes
# on what it was asked to open and leaves here, before Kivy is imported. Importing it
# makes a window, which sat over the first one, never drawn, while the copy started up:
# the desktop showed "Srboli is not responding".
if __name__ == "__main__" and not _HELPER_MODE \
        and not ("ANDROID_ARGUMENT" in os.environ or "ANDROID_STORAGE" in os.environ):
    import app_data
    from core import single_instance
    _config_dir = os.path.dirname(app_data._CONFIG_FILE)
    if not single_instance.acquire(os.path.join(_config_dir, ".srboli.lock")):
        if _OPEN_FILES:
            _lt.write_request(_config_dir, "file:" + "\n".join(_OPEN_FILES))
            print("Srboli is already running; asked it to open", ", ".join(_OPEN_FILES))
        elif _OPEN_TARGET:
            _lt.write_request(_config_dir, _OPEN_TARGET)
            print("Srboli is already running; asked it to open", _OPEN_TARGET)
        else:       # the running copy may be only the small player: ask for all of it
            _lt.write_request(_config_dir, "show")
            print("Srboli is already running.")
        sys.exit(0)
try:
    if _HELPER_MODE:
        raise ImportError("helper mode: no boot log")
    import core.bootlog as _bl
    _bl.log('main.py imported')
except Exception:
    _bl = None
try:
    from core.version import VERSION as _APP_VERSION
except Exception:
    _APP_VERSION = "?"

app_dir = os.path.dirname(os.path.abspath(__file__))
for p in (app_dir, os.path.join(app_dir, "_internal")):
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

from core import certs as _certs
_certs.install()        # before anything downloads

# `main.py --functest [report]` does real work with every tool, in a throw-away
# home folder (core/checks).
if len(sys.argv) > 1 and sys.argv[1] == "--functest":
    from core.checks import main as _functest_main
    sys.exit(_functest_main(sys.argv[2:]))

# ── selftest dispatch ────────────────────────────────────────────────────────
# `main.py --selftest [outfile]` imports every registered screen and exits 0/1
# (CI runs it against the built exe/AppImage: a module PyInstaller left out
# shows up here instead of as a "not available" screen on a user's machine).
if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
    from core.selftest import run as _selftest_run
    sys.exit(_selftest_run(sys.argv[2] if len(sys.argv) > 2 else None))

# ── command line ─────────────────────────────────────────────────────────────
# `main.py --cli <command> ...` runs a tool without a window (core/cli.py).
if len(sys.argv) > 1 and sys.argv[1] == "--cli":
    from core.cli import main as _cli_main
    sys.exit(_cli_main(sys.argv[2:]))

# "main.py --mcp" is an MCP server on stdin/stdout (core/mcp_server.py): off until the user
# switches it on with "--cli mcp-enable", and limited to what they allow.
if len(sys.argv) > 1 and sys.argv[1] == "--mcp":
    from core.mcp_server import serve as _mcp_serve
    sys.exit(_mcp_serve())

# ── overlay dispatch ─────────────────────────────────────────────────────────
# In a PyInstaller build, sys.executable IS Srboli itself (there's no
# separate python interpreter to hand a script path to). So system_stats
# launches the overlay as `Srboli --overlay` instead of `python _overlay_app.py`
# when frozen. This has to be checked and handled BEFORE any Kivy Config
# calls below — Kivy only supports one Window per process, so the overlay
# (which sets its own small always-on-top window config) must take over this
# process completely rather than running after the main app's config exists.
if len(sys.argv) > 1 and sys.argv[1] == "--overlay":
    del sys.argv[1:]        # Kivy reads these on import, and quits at a flag it doesn't know
    sys.path.insert(0, os.path.join(app_dir, "screens"))
    import _overlay_app  # noqa: F401 — runs OverlayApp().run() itself
    sys.exit(0)

# ── cover dispatch ───────────────────────────────────────────────────────────
# `--cover` is the privacy-box / blackout process (tkinter, not Kivy — it
# needs several frameless windows). `--cover-cmd <cmd>` sends one command to
# it (toggle, blackout, ...) and exits; handy as a system keyboard shortcut
# on Wayland where apps cannot register global hotkeys. Neither path may
# import Kivy.
if len(sys.argv) > 1 and sys.argv[1] == "--cover":
    import core.cover_app
    sys.exit(core.cover_app.run())
if len(sys.argv) > 1 and sys.argv[1] == "--cover-cmd":
    import core.cover_app
    sys.exit(core.cover_app.run_cmd(sys.argv[2:]))

# ── cursor overlay dispatch ──────────────────────────────────────────────────
# `--cursor` is the pointer-highlight process (tkinter, Windows). Never imports Kivy.
if len(sys.argv) > 1 and sys.argv[1] == "--cursor":
    import core.cursor_app
    sys.exit(core.cursor_app.run())

# ── input visualizer dispatch ────────────────────────────────────────────────
# `--input-view` is the key / click / clipboard panel (tkinter). Never imports Kivy.
if len(sys.argv) > 1 and sys.argv[1] == "--input-view":
    import core.input_app
    sys.exit(core.input_app.run())

# ── daemon dispatch ──────────────────────────────────────────────────────────
# Unlike --overlay above, this path never touches Kivy at all — core/daemon.py
# and everything it imports is plain stdlib + app_data. It must stay that way:
# the whole point of the daemon is to run with no window and no Kivy import,
# so it can sit in the background without a GPU context or a display.
if len(sys.argv) > 1 and sys.argv[1] == "--daemon":
    import core.daemon
    sys.exit(core.daemon.run())

from kivy.config import Config
# disable_on_activity: Android's SDL feeds every tap twice (a real finger touch
# AND a synthesised mouse touch, 1-4 ms apart; see Touch Test). Kivy's own
# fix is to make the mouse provider ignore itself while a finger touch is
# active, so the ghost never reaches any widget. (Real mouse input, e.g.
# Samsung DeX, still works: no finger touch is active then.)
_ON_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_STORAGE" in os.environ
if _ON_ANDROID:
    Config.set("input", "mouse", "mouse,disable_multitouch,disable_on_activity")
    # The real fix for the "every tap arrives twice" bug: tell SDL not to turn
    # finger touches into mouse events at all (the 'sdl' finger touch is the
    # only one then). Always on: with the ghost mouse touch present the
    # Dashboard list would not scroll at all (a second touch on the same
    # ScrollView), so there is no longer a switch to turn it off.
    os.environ["SDL_TOUCH_MOUSE_EVENTS"] = "0"
else:
    # Desktop: SDL already delivers real touchscreens, and has no ghost taps.
    # With disable_on_activity the mouse is ignored while ANY touch is
    # "active", and Kivy's raw /dev/input reader (the [MTD] lines in the log)
    # can leave one stuck (touchpad / touchscreen), which froze all clicks.
    Config.set("input", "mouse", "mouse,disable_multitouch")
    # file pickers: click selects, double-click opens; Kivy's default 250 ms
    # is shorter than most people's double-click
    Config.set("postproc", "double_tap_time", "400")
    # "%(name)s = probesysfs" makes Kivy read /dev/input itself: a laptop
    # touchpad then counts as a touchscreen, and moving one finger dragged the
    # page. SDL already handles mice, touchpads and real touchscreens.
    for option in ("%(name)s", "hid_%(name)s"):
        Config.remove_option("input", option)
Config.set("kivy", "exit_on_escape", "0")
# Scrolling: start a scroll after ~10sp of travel and give a slow drag 350 ms
# to get there before the touch is handed to the button under the finger
# (the defaults, 20sp / 250 ms, turned slow scrolls into taps on a phone).
Config.set("widgets", "scroll_distance", "10")
Config.set("widgets", "scroll_timeout", "350")
try:
    from core import window_state as _ws
    _ws.restore(Config, _ON_ANDROID)        # desktop: last size / position
except Exception as _e:
    print(f"window state skipped: {_e}")
# A computer opening one song with Srboli gets a small window with only the player;
# the rest stays hidden until "Open in Srboli".
from core import mini_player as _mp
_PLAYER_ONLY = not _ON_ANDROID and not _OPEN_TARGET and _mp.one_song(_OPEN_FILES)
if _PLAYER_ONLY:
    Config.set("graphics", "width", str(_mp.WINDOW_SIZE[0]))
    Config.set("graphics", "height", str(_mp.WINDOW_SIZE[1]))
    Config.set("graphics", "position", "auto")

# Windows groups a script's window under python.exe and shows Python's logo in the
# taskbar unless the program says who it is, before the window exists.
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("somore100.Srboli")
        Config.set("kivy", "window_icon", os.path.join(app_dir, "logo.ico"))   # not saved
    except Exception as _e:
        print(f"taskbar icon: {_e}")

from kivy.core.window import Window
# Fixes a Kivy/Android interaction bug: when a TextInput has focus and the
# on-screen keyboard is up, tapping a Spinner (e.g. Script Mode's "Split
# by:") first dismisses the keyboard. The window resize that follows can
# get read as a "touch outside" by the DropDown that just opened, closing
# it before you can pick anything. "below_target" keeps the window from
# resizing under the focused widget, which avoids that resize-triggered
# dismiss. See screens/script_mode_screen.py for the matching defocus fix.
# (softinput_mode left at Kivy default - see global Spinner fix below)

try:
    from core import clean_env as _ce
    _ce.install()           # programs we launch must not load our bundled libs
except Exception as _e:
    print(f"clean env skipped: {_e}")

from kivy.utils import platform as _platform
if _platform == "android":
    from core import kivy_patches as _kp
    _kp.apply_android(Window, _bl)
    try:
        from core import android_orientation
        android_orientation.follow_phone_rotation(_bl.log if _bl else None)
    except Exception as _e:
        print(f"orientation skipped: {_e}")

try:
    from core import text_handles
    text_handles.install()          # no selection handles left floating after a popup closes
except Exception as _e:
    print(f"text handles skipped: {_e}")

try:
    from core import tap_slop
    tap_slop.install()            # a dragging finger is never a click
except Exception as _e:
    print(f"tap slop skipped: {_e}")

from kivy.core.text import LabelBase
# Register NotoColorEmoji so emoji render properly
_EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
if os.path.exists(_EMOJI_FONT):
    LabelBase.register("NotoEmoji", _EMOJI_FONT)

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager, Screen, NoTransition
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.textinput import TextInput
# Android refuses part of what copy2/copytree/move do after writing the data.
from core import android_copy
android_copy.install()

# Every folder/file picker gets a type-or-paste path bar (core/pathbar.py).
# Must run BEFORE any screen module imports FileChooserIconView.
try:
    import core.pathbar
    core.pathbar.install()
except Exception as _e:
    print(f"pathbar install skipped: {_e}")
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.popup import Popup
from kivy.metrics import dp, sp

import app_data
from core import theme
theme.install()


def try_import(module_path, class_name):
    try:
        import importlib
        cls = getattr(importlib.import_module(module_path), class_name)
        print(f"OK  {class_name}")
        return cls
    except Exception as exc:
        msg = str(exc)
        if isinstance(exc, ModuleNotFoundError) and exc.name:
            pkg = {"PIL": "Pillow", "cv2": "opencv-python",
                   "yaml": "PyYAML"}.get(exc.name.split(".")[0],
                                         exc.name.split(".")[0])
            msg = (f"Needs the '{exc.name}' module.\n"
                   f"Install it with:  pip install {pkg}")
        print(f"!!  {class_name}: {msg}")
        return _placeholder(class_name, msg)


def _placeholder(class_name, msg):
    """A screen that says why a tool is not there."""
    class Placeholder(Screen):
        def __init__(self, **kw):
            super().__init__(**kw)
            b = BoxLayout(orientation="vertical", padding=20, spacing=10)
            b.add_widget(Label(
                text=f"[b]{class_name}[/b]\nnot available\n\n{msg}",
                markup=True, font_size=sp(13), halign="center"))
            btn = Button(text="Back", size_hint_y=None, height=dp(48))
            btn.bind(on_release=lambda *a: setattr(
                self.manager, "current", "dashboard"))
            b.add_widget(btn)
            self.add_widget(b)
    return Placeholder


def build_screen(route, module_path, class_name):
    """The tool's screen. One that fails while being built shows why instead: a single
    broken tool must not stop Srboli from starting."""
    cls = try_import(module_path, class_name)
    try:
        return cls(name=route)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        if _bl:
            _bl.log(f"building {route} failed: {type(exc).__name__}: {exc}")
        return _placeholder(class_name, f"{type(exc).__name__}: {exc}")(name=route)


from screens.registry import SCREENS, LABELS, GROUPS
from screens.dashboard_screen import Dashboard
from core.navigation import GuardedScreenManager, open_screen, install_keys
from core import permissions
from screens.settings_screen import (load_settings, effective_menu_order,
                                     update_dashboard_state)

# "settings" is a core route like "dashboard" — always eager-loaded,
# not part of the manageable/hideable list in registry.SCREENS.
SETTINGS_ROUTE = ("settings", "screens.settings_screen", "SettingsScreen")
# core screens: never removable, and built only when first opened (they cost the
# launch more than the menu itself)
CORE_ROUTES = (SETTINGS_ROUTE, ("manage_tools", "screens.manage_tools_screen", "ManageToolsScreen"),
               ("tests", "screens.tests_screen", "TestsScreen"))


def ensure_screen_loaded(sm, route):
    """Build + add a screen to the ScreenManager if it isn't already
    present. Used both eagerly (non-lazy startup) and on-demand (lazy
    mode, or a Quick Switcher bind targeting a not-yet-built screen).
    Returns True if the screen is present after this call."""
    if sm.has_screen(route):
        return True
    for r, mod, cls_name in CORE_ROUTES:
        if r == route:
            sm.add_widget(build_screen(route, mod, cls_name))
            return True
    try:
        if route in load_settings().get("removed", []):
            return False                      # removed for good (Settings)
    except Exception:
        pass
    for r, mod, cls_name in SCREENS:
        if r == route:
            import time as _t
            _t0 = _t.monotonic()
            sm.add_widget(build_screen(route, mod, cls_name))
            try:
                import core.advlog as _al
                _al.did(f"built screen {route} in {_t.monotonic() - _t0:.2f}s",
                        "build")
            except Exception:
                pass
            return True
    return False


def _set_minimum_size():
    """The window can't be dragged so small that the tools stop fitting."""
    from kivy.metrics import dp
    Window.minimum_width, Window.minimum_height = int(dp(420)), int(dp(520))


class SrboliApp(App):
    _asked_permissions = set()
    _player_only = False        # the window holds nothing but the small player

    def _show_whole_app(self):
        """From the small player's window to the normal one."""
        if not self._player_only:
            return
        self._player_only = False
        from kivy.metrics import dp
        from core import window_state
        width, height = window_state.saved_size() or (int(dp(900)), int(dp(700)))
        if _mp.MiniPlayer.current:          # put away, not closed: closing quits
            _mp.MiniPlayer.current._stop()
        Window.size = (width, height)
        _set_minimum_size()

    def _open_route(self, route):
        """Open a tool: 'Loading...' first if it must be built, then ask for
        the Android permission it needs (in context, once)."""
        open_screen(self.root, route,
                    lambda r: ensure_screen_loaded(self.root, r),
                    after=self._ask_permission)

    def _open_external(self, item):
        """A file or text another app sent us ("Open with" / "Share"): a small
        chooser first, so the user decides what Srboli does with it."""
        from kivy.clock import Clock
        from kivy.metrics import dp, sp
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.label import Label
        from kivy.uix.popup import Popup
        from core import open_with_core

        def deliver_to(route, action):
            self._open_route(route)

            def deliver(dt2):
                try:
                    scr = self.root.get_screen(route)
                    files = open_with_core.taken(route, item)
                    if action == "set_text":
                        scr.set_text(item["text"])
                    elif action == "open_path":
                        # the viewers take several files, the editor one
                        scr.open_path(*(files if route in ("image_viewer", "media_viewer")
                                        else [item["path"]]))
                    elif action == "play":
                        scr.play(*files)
                    elif action == "use":
                        scr.use(item["path"])
                    elif action == "add":
                        for path in files:
                            scr.add_path(path)
                    else:
                        scr.inspect(item["path"])
                    total = 1 + len(item.get("more", []))
                    if len(files) < total:
                        from core.toast import toast
                        toast(f"Only {len(files)} of the {total} files could be opened "
                              f"in {LABELS.get(route, route)}.", 6)
                except Exception as e:
                    if _bl:
                        _bl.log(f"open-with delivery failed: {e}")
            Clock.schedule_once(deliver, 0.4)

        def chooser():
            try:
                size = (os.path.getsize(item["path"])
                        if item.get("kind") == "file" else None)
                removed = load_settings().get("removed", [])
                opts = open_with_core.choices(item, size, removed)
                if not opts:
                    from core.toast import toast
                    toast("The tools that could open this were removed (Settings, "
                          "Manage tools).", 6)
                    return
                what = item.get("name") or "shared text"
                if item.get("more"):
                    what = f"{what}  and {len(item['more'])} more"
                lay = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
                lbl = Label(text=str(what), font_size=sp(13), shorten=True,
                            shorten_from="right", size_hint_y=None, height=dp(30))
                lay.add_widget(lbl)
                pop = Popup(title="Open in Srboli", content=lay,
                            size_hint=(0.9, None),
                            height=dp(150 + 54 * len(opts)))
                for route, action, text in opts:
                    b = Button(text=text, font_size=sp(14))
                    b.bind(on_release=lambda w, r=route, a=action:
                           (pop.dismiss(), deliver_to(r, a)))
                    lay.add_widget(b)
                cancel = Button(text="Cancel", font_size=sp(14),
                                size_hint_y=None, height=dp(44))
                cancel.bind(on_release=lambda w: pop.dismiss())
                lay.add_widget(cancel)
                pop.open()
            except Exception as e:
                if _bl:
                    _bl.log(f"open-with failed: {e}")

        def go(dt):
            if _bl and item.get("kind") == "file":       # the kind of file, never its name
                _bl.log(f"open-with: a {os.path.splitext(item.get('path', ''))[1] or 'plain'} file")
            # a sound opens the small player first; "Open in Srboli" there
            # leads to the full chooser
            if open_with_core.is_audio(item) and not item.get("from_overlay") \
                    and not item.get("more"):
                try:
                    from core.mini_player import MiniPlayer
                    if self.root.has_screen("music"):       # one song at a time
                        getattr(self.root.get_screen("music"), "_stop", lambda: None)()
                    def full():
                        self._show_whole_app()
                        chooser()
                    # on a computer the player is all there is to see until you close it
                    player = MiniPlayer(item["path"], item.get("name"), on_open_in_app=full,
                                        on_close=self.stop if self._player_only else None,
                                        focus=not _ON_ANDROID)
                    player.show()
                    if self._player_only:       # the window just fits the player
                        Window.size = (Window.width, player.window_height())
                    if _bl:
                        _bl.log("open-with: small player on screen")
                    return
                except Exception as e:
                    if _bl:
                        _bl.log(f"mini player failed: {e}")
            self._show_whole_app()
            chooser()
        Clock.schedule_once(go, 0)

    def _ask_permission(self, route):
        try:
            from core import android_storage as _as
            kind = permissions.needed(
                route, _ON_ANDROID, _as.has_full_storage_access(),
                _as.has_notification_permission(), self._asked_permissions)
            if not kind:
                return
            self._asked_permissions.add(kind)
            from screens.dialogs import confirm_popup

            def allow():
                if kind == "storage":
                    _as.request_basic_permissions()
                    _as.request_full_storage_access()
                else:
                    _as.request_notification_permission()
            confirm_popup("Permission needed", permissions.REASONS[kind],
                          allow, yes_text="Allow")
        except Exception as e:
            print(f"permission prompt skipped: {e}")

    def on_pause(self):
        if _bl:
            _bl.log("on_pause (app went to the background)")
        return True

    def on_resume(self):
        if _bl:
            _bl.log("on_resume (app is back)")

    def on_stop(self):
        try:
            from core import window_state
            if not self._player_only:       # its small size is not yours to keep
                window_state.save(Window, _ON_ANDROID)
        except Exception as e:
            print(f"window state not saved: {e}")

    def _back_at_home(self):
        if _platform == "android":
            self.stop()
            return True
        return False

    def _reminder_tick(self, dt):
        """Due reminders fire while the app is open. When the background service runs it
        does it, and the app only steps in for one the service failed to show. A reminder
        the system can't show appears inside the app."""
        def inside(title, message):
            from kivy.clock import Clock
            from screens.dialogs import message_popup
            Clock.schedule_once(lambda dt: message_popup(title, message), 0)

        def send(title, message, rid, when):
            if _ON_ANDROID:         # through the alarm's own code: never shown twice
                from core import reminder_alarms
                shown = reminder_alarms.show(rid, when, title, message)
            else:
                from core import notify
                shown = notify.send_notification(title, message)
            if not shown:
                inside(title, message)
            return True

        def work():
            try:
                import core.reminders_core as rc
                late = (rc.SERVICE_GRACE
                        if not _ON_ANDROID and rc.service_has_it() else 0)
                rc.fire_due(send, late_by=late, details=True)
            except Exception as e:
                print(f"Reminder tick failed: {e}")
        if _ON_ANDROID:
            work()              # no service to ask, and notifications need this thread
        else:
            import threading
            threading.Thread(target=work, daemon=True).start()

    def build(self):
        try:                    # the window's own icon (not Kivy's)
            here = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
            if os.path.isfile(os.path.join(here, "logo.png")):
                # App.icon: run() sets the window's icon from it after build(), and
                # without it puts Kivy's own logo back
                self.icon = Window.icon = os.path.join(here, "logo.png")
        except Exception as e:
            print(f"window icon skipped: {e}")
        if _bl:
            _bl.log("App.build start")
            _bl.start_watchdog()
        self.title = "Srboli"
        self._player_only = _PLAYER_ONLY
        _cfg0 = load_settings()
        import core.navigation as _nav
        _nav.LOADING_STYLE = _cfg0.get("loading_style", "none")
        if _cfg0.get("transition", "fade") == "fade":
            from kivy.uix.screenmanager import FadeTransition
            _trans = FadeTransition(duration=0.12)
        else:
            _trans = NoTransition()
        sm = GuardedScreenManager(transition=_trans)
        sm.add_widget(Dashboard(open_route=self._open_route,
                                version=_APP_VERSION, welcome=True, name="dashboard"))
        sm.loader = lambda route: ensure_screen_loaded(sm, route)

        settings_cfg = load_settings()
        lazy = settings_cfg.get("lazy_load", True)
        if lazy:
            # Everything is built on first navigation via ensure_screen_loaded(),
            # except the Quick Switcher on a computer, where its hotkeys live.
            if not _ON_ANDROID:
                ensure_screen_loaded(sm, "quickswitcher")
        else:
            for route, mod, cls_name in SCREENS:
                if route in settings_cfg.get("removed", []):
                    continue
                sm.add_widget(build_screen(route, mod, cls_name))
        sm.current = "dashboard"

        try:
            from core import hover as _hover, pin as _pin
            from screens.registry import DESCRIPTIONS as _DESC

            def _pin_screen(manager, screen):
                from kivy.clock import Clock as _C
                put = lambda dt: _pin.attach(screen, load_settings().get("pin_button", True))
                put(0)
                _C.schedule_once(put, 0.3)      # screens that build themselves late
            import core.pathbar as _pb
            _pb.PREVIEW_ON = lambda: load_settings().get("file_preview", True)
            _pb.THUMBS_ON = lambda: load_settings().get("file_thumbs", True)
            _pb.LIST_ICONS = lambda: load_settings().get("file_list_icons", True)
            sm.bind(current_screen=_pin_screen)
            _pin_screen(sm, sm.current_screen)
            if _hover.supported():
                self._hover = _hover.Hover(
                    lambda: load_settings().get("hover_tips", True), _DESC)
        except Exception as _e:
            print(f"pin / hover unavailable: {_e}")

        try:
            import core.advlog as _advlog
            _advlog.install(Window, sm)
            _advlog.set_enabled(settings_cfg.get("advanced_logging", False))
        except Exception as _e:
            print(f"advanced logging unavailable: {_e}")

        # Show the dashboard first, then build the remaining screens one at
        # a time in idle time (Kivy widgets must be built on the main thread,
        # so this is spread over frames rather than done in one long freeze).
        # Opening a screen that isn't built yet still builds it on demand.
        if _bl and _bl.flag("Srboli_safe_mode"):
            _bl.log("safe mode: background preload skipped")
        elif lazy and settings_cfg.get("preload_bg", False):
            from kivy.clock import Clock as _PClock
            from core import dashboard_core
            from screens.settings_screen import effective_menu_order, groups_in_use
            _pending = dashboard_core.load_order(
                effective_menu_order(), groups_in_use(), settings_cfg.get("group_overrides"),
                settings_cfg.get("pinned", ()), settings_cfg.get("recent", ()))
            # a phone takes about a second over these: they wait until they are opened
            _slow = ("fast_transfer", "gallery") if _ON_ANDROID else ()
            _pending = [r for r in _pending if r not in _slow]
            _last_input = [_PClock.get_time()]

            def _note_input(*a):
                _last_input[0] = _PClock.get_time()
            Window.bind(on_touch_down=_note_input, on_touch_move=_note_input,
                        on_touch_up=_note_input, on_key_down=_note_input,
                        mouse_pos=_note_input)

            def _preload_step(dt):
                while _pending and sm.has_screen(_pending[0]):
                    _pending.pop(0)
                if not _pending:
                    return False
                # Building a screen blocks the UI for as long as it takes, so
                # only do it when the user has been idle for a moment.
                if _PClock.get_time() - _last_input[0] < (2.0 if _ON_ANDROID else 1.0):
                    return True
                route = _pending.pop(0)
                if _bl:
                    _bl.log(f"preload start {route}")
                try:
                    ensure_screen_loaded(sm, route)
                except Exception as e:
                    print(f"Preload of {route} failed: {e}")
                    if _bl:
                        _bl.log(f"preload FAILED {route}: {e}")
                if _bl:
                    _bl.log(f"preload done  {route}")
                return bool(_pending)

            # on a phone, let the first taps and scrolls through before starting
            _PClock.schedule_once(
                lambda dt: _PClock.schedule_interval(_preload_step, 0.4 if _ON_ANDROID else 0.1),
                4.0 if _ON_ANDROID else 1.0)

        # helper programs (ffmpeg, yt-dlp) Srboli downloaded are found like installed ones,
        # and the missing ones are fetched quietly, unless switched off in Settings
        try:
            from core import helpers_core
            helpers_core.add_to_path()
            # never from a test run, which has its settings somewhere else
            if settings_cfg.get("helpers_auto", True) and not os.environ.get("SRBOLI_CONFIG_FILE"):
                from kivy.clock import Clock as _HClock
                _HClock.schedule_once(lambda dt: helpers_core.download_missing(), 8)
        except Exception as e:
            print(f"helper programs unavailable: {e}")

        # "Tell me when a new version is out" (Settings, off by default)
        if settings_cfg.get("update_check") and not os.environ.get("SRBOLI_CONFIG_FILE"):
            from kivy.clock import Clock as _UClock

            def _look_for_update(dt):
                from screens import update_popup
                update_popup.check_quietly()
            _UClock.schedule_once(_look_for_update, 12)

        # Android permissions are no longer requested here: a tool asks the
        # first time it is opened (SrboliApp._ask_permission), with a reason.

        # Due reminders are checked from inside the app too. A phone also gets an
        # Android alarm for each, so they ring with Srboli closed.
        if not os.environ.get("SRBOLI_CONFIG_FILE"):
            from kivy.clock import Clock as _RClock
            _RClock.schedule_interval(self._reminder_tick, 20)
            if _ON_ANDROID:
                from core import reminder_alarms, reminders_core
                reminders_core.AFTER_SAVE.append(reminder_alarms.sync)
                _RClock.schedule_once(lambda dt: reminder_alarms.sync(), 2)

        if _platform == "android":
            try:
                from kivy.clock import Clock
                from core import android_intent

                def not_opened(message):
                    from core.toast import toast
                    if _bl:
                        _bl.log(f"open-with: {message}")
                    toast(f"Couldn't open what was sent: {message[:90]}", 6)

                from screens.incoming_popup import IncomingPopup
                Clock.schedule_once(lambda dt: android_intent.install(
                    self._open_external, on_error=not_opened,
                    on_copy=IncomingPopup()), 1.0)
            except Exception as e:
                print(f"Open-with not installed: {e}")

        # Install global quick switcher (works from any screen)
        try:
            from screens.quickswitcher_screen import install_global_switcher
            install_global_switcher(
                sm, ensure_loader=(lambda r: ensure_screen_loaded(sm, r)),
                opener=self._open_route)
        except Exception as e:
            print(f"QuickSwitcher not installed: {e}")

        install_keys(Window, sm,
                     focus_search=lambda: sm.get_screen("dashboard").focus_search(),
                     on_back_at_home=self._back_at_home)

        if _bl:
            _bl.log("App.build end (dashboard ready)")
            from kivy.clock import Clock as _FC
            _FC.schedule_once(lambda dt: _bl.log("first frame after build"), 0)
            _seen_touch = []

            def _first_touch(win, touch, *a):
                if not _seen_touch:
                    _seen_touch.append(1)
                    _bl.log(f"first touch reached the window "
                            f"(device={touch.device})")
            Window.bind(on_touch_down=_first_touch)

            # Freeze probe: for the first touches say what they hit, so a log
            # from a frozen run tells "no touch reached Kivy" from "touches
            # arrived but no widget reacted" (and what was on top).
            _probe = {"n": 0, "presses": 0, "rel": 0}
            try:
                from kivy.uix.behaviors.button import ButtonBehavior as _BBp
                _orig_press = _BBp._do_press

                def _do_press(self, *a):
                    _probe["presses"] += 1
                    return _orig_press(self, *a)
                _BBp._do_press = _do_press
            except Exception:
                pass

            def _probe_touch(kind):
                def cb(win, touch, *a):
                    if _probe["n"] >= 40:
                        return
                    _probe["n"] += 1
                    try:
                        top = [type(w).__name__ for w in Window.children][:4]
                        _bl.log(f"touch {kind} dev={touch.device} "
                                f"pos=({touch.x:.0f},{touch.y:.0f}) "
                                f"window children={top} screen={sm.current} "
                                f"button presses so far={_probe['presses']}")
                    except Exception:
                        pass
                return cb
            Window.bind(on_touch_down=_probe_touch("down"),
                        on_touch_up=_probe_touch("up"))

            # Same facts on stdout (adb logcat shows them live as "python"),
            # plus a heartbeat every 4 s: frames drawn, window size, touches
            # seen and buttons pressed. Frozen UI = which number stops moving.
            _hb = {"down": 0, "up": 0}

            def _count(kind):
                def cb(win, touch, *a):
                    _hb[kind] += 1
                    if _hb[kind] <= 60:
                        print(f"SRB touch {kind} dev={touch.device} "
                              f"pos=({touch.x:.0f},{touch.y:.0f}) "
                              f"screen={sm.current} presses={_probe['presses']}")
                return cb
            Window.bind(on_touch_down=_count("down"), on_touch_up=_count("up"))

            _beats = []

            def _heartbeat(dt):
                from kivy.clock import Clock as _HC
                _beats.append(1)
                try:
                    paused = getattr(Window, "_pause_loop", None)
                    print(f"SRB alive frames={_HC.frames} win={Window.size} "
                          f"down={_hb['down']} up={_hb['up']} "
                          f"presses={_probe['presses']} paused={paused} "
                          f"screen={sm.current} "
                          f"kids={[type(w).__name__ for w in Window.children][:4]}")
                except Exception as e:
                    print(f"SRB heartbeat error {e}")
                return len(_beats) < 15           # a minute: after that the start is over
            from kivy.clock import Clock as _HBC
            _HBC.schedule_interval(_heartbeat, 4.0)
        self._setup_open_requests(sm)
        return sm

    def _setup_open_requests(self, sm):
        """Open the tool named by --open, and keep listening for later launches that ask the
        running copy to open one."""
        from kivy.clock import Clock
        folder = os.path.dirname(app_data._CONFIG_FILE)
        import mimetypes

        def show_files(paths):
            paths = [x for x in paths if os.path.isfile(x)]
            if paths:
                path = paths[0]
                self._open_external({"kind": "file", "path": path, "name": os.path.basename(path),
                                     "mime": mimetypes.guess_type(path)[0] or "",
                                     "more": paths[1:]})

        def go(target):
            if self._keep_going:                    # it may be running out of sight
                self._keep_going.show()
            if target == "show":                    # Srboli was started again
                self._show_whole_app()
                try:
                    from kivy.core.window import Window
                    Window.raise_window()
                except Exception:
                    pass
                return
            if target.startswith("file:"):
                if _bl:
                    _bl.log("open request from a second launch")
                try:
                    from kivy.core.window import Window
                    Window.raise_window()
                except Exception:
                    pass
                return show_files(target[5:].split("\n"))
            self._show_whole_app()
            route = _lt.resolve(target)
            if route is None:
                print(f"--open: no tool matches '{target}'")
                return
            if route in load_settings().get("removed", []):
                from core.toast import toast
                toast(f"{LABELS.get(route, route)} was removed (Settings, Manage tools).", 6)
                return
            try:
                from kivy.core.window import Window
                Window.raise_window()
            except Exception:
                pass
            self._open_route(route)

        if _OPEN_TARGET:
            Clock.schedule_once(lambda dt: go(_OPEN_TARGET), 0.2)
        if _OPEN_FILES:
            Clock.schedule_once(lambda dt: show_files(_OPEN_FILES),
                                0 if self._player_only else 0.3)
        self._keep_going = None
        if not _ON_ANDROID:
            try:                                 # close the window, keep playing
                from kivy.core.window import Window
                from core.keep_going import KeepGoing
                self._keep_going = KeepGoing(self, sm, Window)
            except Exception as e:
                print(f"keep going: {e}")
            try:                                 # files dragged onto the window
                from core import drop
                self._drop = drop.install(sm)
            except Exception as e:
                print(f"drag and drop: {e}")
            _lt.take_request(folder)             # forget anything stale from before this start
            Clock.schedule_interval(
                lambda dt: (lambda t: go(t) if t else None)(_lt.take_request(folder)), 1.0)


if __name__ == "__main__":
    if not _ON_ANDROID and not _PLAYER_ONLY:
        _set_minimum_size()
    SrboliApp().run()
