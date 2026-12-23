# screens/update_popup.py - "Check for updates": what is new, and one button that gets it.
# Logic: core/updater_core.py. On phones Android's own installer asks before anything changes.
import os
import subprocess
import sys
import threading
import time
import webbrowser

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.utils import platform

import app_data
from core import theme
from core import updater_core as core
from core.jsonio import read_json, write_json_atomic
from core.version import VERSION

ANDROID = platform == "android"
BUTTON = {"apk": "Download and install", "appimage": "Download and replace",
          "windows": "Download", "mac": "Download", "deb": "Download and open",
          "rpm": "Download and open"}


def kind():
    return core.install_kind(android=ANDROID)


def state_file():
    return os.path.join(app_data.subdir("updates"), "state.json")


def state():
    return read_json(state_file(), {}) or {}


def remember(**changes):
    try:
        write_json_atomic(state_file(), dict(state(), **changes))
    except OSError:
        pass


def _later(fn, *args):
    Clock.schedule_once(lambda dt: fn(*args), 0)


def downloads_folder():
    folder = os.path.join(os.path.expanduser("~"), "Downloads")
    return folder if os.path.isdir(folder) else app_data.subdir("updates")


def open_with_system(path):
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select,", path])
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class UpdatePopup(Popup):
    def __init__(self, found=None, how=None, **kw):
        self.how = how or kind()
        self._cancel = threading.Event()
        self._busy = False
        self.found = None
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(6))
        self.head = Label(text="Asking GitHub...", font_size=sp(16), size_hint_y=None,
                          height=dp(30))
        box.add_widget(self.head)
        scroll = ScrollView(do_scroll_x=False)
        self.notes = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                           halign="left", valign="top")
        self.notes.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                        texture_size=lambda w, v: setattr(w, "height", v[1]))
        scroll.add_widget(self.notes)
        box.add_widget(scroll)
        self.status = Label(text="", font_size=sp(12), size_hint_y=None, height=dp(56),
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        box.add_widget(self.status)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.go_btn = Button(text="", disabled=True, font_size=sp(13))
        self.go_btn.bind(on_release=lambda *a: self.go())
        later = Button(text="Close", font_size=sp(13), size_hint_x=0.5)
        later.bind(on_release=lambda *a: self.dismiss())
        row.add_widget(self.go_btn)
        row.add_widget(later)
        box.add_widget(row)
        super().__init__(title="Updates", content=box, size_hint=(0.92, 0.8), **kw)
        self.bind(on_dismiss=lambda *a: self._cancel.set())
        if found:
            self.show(found)

    def look(self):
        def work():
            try:
                _later(self.show, core.latest(self.how))
            except core.UpdateError as e:
                _later(self.say, "Could not check.", str(e))
        threading.Thread(target=work, daemon=True).start()

    def say(self, head, status=""):
        self.head.text, self.status.text = head, status

    def show(self, found):
        self.found = found
        if not core.newer(found["version"], VERSION):
            self.say(f"You have the newest version ({VERSION}).")
            return
        self.head.text = f"Srboli {found['version']} is out. You have {VERSION}."
        self.notes.text = found["notes"][:1500]
        if self.how == "source":
            self.status.text = "You run Srboli from source: update with git pull."
        elif not found["url"]:
            self.status.text = "This release has no file for your system yet."
        else:
            size = f" ({found['size'] // 1_000_000} MB)" if found["size"] else ""
            self.go_btn.text = BUTTON[self.how] + size
            self.go_btn.disabled = False
            return
        self.go_btn.text = "Open the download page"
        self.go_btn.disabled = False

    def progress(self, done, total):
        if total:
            _later(setattr, self.status, "text", f"Downloading... {done * 100 // total}%")

    def go(self):
        if self.found is None or self._busy:
            return
        if self.how == "source" or not self.found["url"]:
            webbrowser.open(core.PAGE)
            return
        updater = activity = None
        if self.how == "apk":
            # classes must be fetched here: other threads cannot find the app's own
            from jnius import autoclass
            updater = autoclass("org.somore100.srboli.Updater")
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            if not updater.allowed(activity):
                updater.askPermission(activity)
                self.status.text = ("Turn on \"Allow from this source\" for Srboli, come "
                                    "back and press the button again.")
                return
        self._busy, self.go_btn.disabled = True, True
        self.status.text = "Downloading..."
        threading.Thread(target=self._get, args=(updater, activity), daemon=True).start()

    def _get(self, updater, activity):
        found, stop = self.found, self._cancel.is_set
        try:
            if self.how == "apk":
                path = core.download(found, app_data.subdir("updates"), self.progress, stop)
                address = updater.toDownloads(activity, path, found["name"])
                os.remove(path)
                updater.install(activity, address)
                done = "Android's installer is asking. If nothing appears, open the file in Downloads."
            elif self.how == "appimage":
                core.replace_appimage(found, os.environ["APPIMAGE"], self.progress, stop)
                done = "Done. Close Srboli and open it again to use the new version."
            else:
                path = core.download(found, downloads_folder(), self.progress, stop)
                # zips: show where it is; packages: hand to the software installer
                open_with_system(os.path.dirname(path) if self.how == "mac" else path)
                done = {"windows": f"Saved to {path}. Close Srboli, then unzip it over your "
                                   "old folder.",
                        "mac": f"Saved to {path}. Close Srboli, then unzip and replace the app.",
                        }.get(self.how, f"Saved to {path}. Install it with your software "
                                        "installer, then open Srboli again.")
            _later(self._done, done)
        except Exception as e:
            _later(self._failed, str(e))
        finally:
            if activity is not None:
                import jnius
                jnius.detach()

    def _done(self, message):
        self._busy = False
        self.status.text = message

    def _failed(self, message):
        self._busy, self.go_btn.disabled = False, False
        self.status.text = f"It did not work: {message}"


def check_now():
    """The button in Settings."""
    popup = UpdatePopup()
    popup.open()
    popup.look()
    return popup


def check_quietly():
    """At start-up, if asked for: at most once a day, and only speaks when there is news."""
    if not core.due(state()):
        return
    how = kind()

    def work():
        try:
            found = core.latest(how)
        except core.UpdateError as e:
            print(f"update check: {e}")
            return

        def tell():
            remember(looked=time.time())
            if core.worth_telling(found, VERSION, state()):
                popup = UpdatePopup(found=found, how=how)
                popup.bind(on_dismiss=lambda *a: remember(skipped=found["version"]))
                popup.open()
        _later(tell)

    threading.Thread(target=work, daemon=True).start()
