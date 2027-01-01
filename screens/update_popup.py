# screens/update_popup.py - "Check for updates": what is new, and one button that gets it.
# Logic: core/updater_core.py. On phones Android's own installer asks before anything changes.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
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
          "windows": "Download", "mac": "Download", "deb": "Download and install",
          "rpm": "Download and install"}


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
        self._phone = None          # (Updater, activity) once a phone download is known
        self._poll = None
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
        self.status = Label(text="", font_size=sp(12), size_hint_y=None, height=dp(72),
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        box.add_widget(self.status)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.go_btn = Button(text="", disabled=True, font_size=sp(13))
        self.go_btn.bind(on_release=lambda *a: self.go())
        self.close_btn = Button(text="Close", font_size=sp(13), size_hint_x=0.5)
        self.close_btn.bind(on_release=lambda *a: self.dismiss())
        row.add_widget(self.go_btn)
        row.add_widget(self.close_btn)
        box.add_widget(row)
        super().__init__(title="Updates", content=box, size_hint=(0.92, 0.8), **kw)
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
            if self.how == "apk" and ANDROID:
                self._pick_up()
            return
        self.go_btn.text = "Open the download page"
        self.go_btn.disabled = False

    def go(self):
        if self.found is None:
            return
        if self._busy:
            self.stop()
            return
        if self.how == "source" or not self.found["url"]:
            webbrowser.open(core.PAGE)
            return
        if self.how == "apk":
            self._phone_go()
            return
        self._cancel = threading.Event()
        self._working("Downloading...")
        threading.Thread(target=self._get, args=(self._cancel,), daemon=True).start()

    def stop(self):
        self._cancel.set()
        if self._poll is not None:
            self._poll.cancel()
            self._poll = None
            updater, activity = self._phone
            number = (state().get("download") or {}).get("id")
            if number is not None:
                updater.remove(activity, number)
            remember(download=None)
            self._rest("Stopped.")

    def _working(self, message):
        """A download is running: the popup can be hidden and the button stops it."""
        global _running
        _running = self
        self._busy = True
        self.status.text = message
        self.go_btn.text, self.go_btn.disabled = "Stop download", False
        self.close_btn.text = "Hide"

    def _rest(self, message):
        global _running
        _running = None
        self._busy = False
        self.status.text = message
        self.close_btn.text = "Close"
        self.go_btn.text = BUTTON[self.how]
        self.go_btn.disabled = False

    # ----- computers: our own thread, which runs on while the window is minimised -----
    def _get(self, cancel):
        found, stop = self.found, cancel.is_set
        try:
            if self.how == "appimage":
                core.replace_appimage(found, os.environ["APPIMAGE"], self.progress, stop)
                done = "Done. Close Srboli and open it again to use the new version."
            elif self.how in core.INSTALLERS:
                path = core.download(found, downloads_folder(), self.progress, stop)
                _later(self._installing)
                ok, why = core.install_package(self.how, path)
                if not ok:
                    _later(self._failed, why)
                    return
                done = "Installed. Close Srboli and open it again to use the new version."
            else:
                path = core.download(found, downloads_folder(), self.progress, stop)
                # zips: show where it is
                open_with_system(os.path.dirname(path) if self.how == "mac" else path)
                done = {"windows": f"Saved to {path}. Close Srboli, then unzip it over your "
                                   "old folder.",
                        "mac": f"Saved to {path}. Close Srboli, then unzip and replace the app.",
                        }.get(self.how, f"Saved to {path}.")
            _later(self._done, done)
        except Exception as e:
            _later(self._failed, "Stopped." if stop() else f"It did not work: {e}")

    def _installing(self):
        self.status.text = "Installing... type your password if the system asks."
        self.go_btn.disabled = True             # a half-done install cannot be stopped

    def progress(self, done, total):
        if total and not self._cancel.is_set():
            _later(setattr, self.status, "text", f"Downloading... {done * 100 // total}%")

    def _done(self, message):
        self._rest(message)
        self.go_btn.disabled = True

    def _failed(self, message):
        self._rest(message)

    # ----- phones: Android's download manager, which needs no open app -----
    def _android(self):
        if self._phone is None:
            # classes must be fetched on the main thread: others cannot find the app's own
            from jnius import autoclass
            self._phone = (autoclass("org.somore100.srboli.Updater"),
                           autoclass("org.kivy.android.PythonActivity").mActivity)
        return self._phone

    def _pick_up(self):
        """A download of this version was started before: show how far it is."""
        saved = state().get("download") or {}
        if saved.get("version") != self.found["version"]:
            return
        updater, activity = self._android()
        if updater.status(activity, saved["id"]) != "gone":
            self._watch()

    def _watch(self):
        self._working("Downloading...")
        self._poll = Clock.schedule_interval(lambda dt: self._look_at_download(), 1.0)
        self._look_at_download()

    def _phone_go(self):
        updater, activity = self._android()
        try:
            if not updater.allowed(activity):
                updater.askPermission(activity)
                self.status.text = ("Turn on \"Allow from this source\" for Srboli, come "
                                    "back and press the button again.")
                return
            old = (state().get("download") or {}).get("id")
            if old is not None:
                updater.remove(activity, old)       # no pile of old APKs in Downloads
            number = updater.start(activity, self.found["url"], self.found["name"])
        except Exception as e:
            self.status.text = f"It did not work: {e}"
            return
        remember(download={"id": number, "version": self.found["version"]})
        self._watch()

    def _look_at_download(self):
        updater, activity = self._phone
        number = (state().get("download") or {}).get("id")
        answer = updater.status(activity, number).split() if number is not None else ["gone"]
        if answer[0] in ("running", "waiting"):
            done, total = int(answer[1]), int(answer[2])
            percent = f" {done * 100 // total}%" if total > 0 else ""
            self.status.text = (f"Waiting for the network...{percent}" if answer[0] == "waiting"
                                else f"Downloading...{percent}\nYou can leave Srboli; "
                                     "it carries on.")
            return True
        self._poll.cancel()
        self._poll = None
        if answer[0] != "done":
            updater.remove(activity, number)
            remember(download=None)
            self._rest("It did not work: the download failed. Try again.")
            return False
        self.status.text = "Checking the file..."
        self.go_btn.disabled = True
        threading.Thread(target=self._check, args=(number,), daemon=True).start()
        return False

    def _check(self, number):
        updater, activity = self._phone
        try:
            _later(self._checked, number, updater.sha256(activity, number), "")
        except Exception as e:
            _later(self._checked, number, "", str(e))
        finally:
            import jnius
            jnius.detach()

    def _checked(self, number, digest, problem):
        updater, activity = self._phone
        if digest != self.found["sha256"]:
            updater.remove(activity, number)
            remember(download=None)
            self._rest("It did not work: " +
                       (problem or "the download is damaged or was changed. Try again."))
            return
        self._rest("Android's installer is asking. If nothing appears, press Install.")
        self.go_btn.text = "Install"
        updater.install(activity, updater.address(activity, number))


_running = None      # the popup whose download is still going, hidden or not


def check_now():
    """The button in Settings."""
    if _running is not None:
        _running.open()
        return _running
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
