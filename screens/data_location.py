# screens/data_location.py - where Srboli keeps its data: show it, move it,
# clear the cache, wipe everything. Lives in Settings.
#
# Moving runs in a thread (it can be a lot of files); app_data.set_data_dir
# copies with verification and only switches once every file is safe.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.label import Label
from kivy.uix.popup import Popup

import app_data
from core.android_storage import shared_storage_root
from screens.dialogs import confirm_popup, message_popup


def _phone_hint(error):
    """What to do about a refusal, which only Android needs telling."""
    if isinstance(error, PermissionError) and "ANDROID_ARGUMENT" in os.environ:
        return ("\n\nAndroid settings > Apps > Srboli > Permissions > allow file access "
                "(all files), then try again.")
    return ""


class DataLocation(BoxLayout):
    def __init__(self, **kw):
        super().__init__(orientation="vertical", size_hint_y=None,
                         height=dp(270), spacing=dp(6), **kw)
        self._label = Label(font_size=sp(11), halign="left", valign="middle",
                            color=(0.5, 0.8, 1, 1), size_hint_y=None,
                            height=dp(40))
        self._label.bind(size=lambda w, v: setattr(w, "text_size", (v[0], None)))
        self.add_widget(self._label)
        row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        self._buttons = []
        for text, cb, color in (
                ("Move data...", self._choose_folder, (0.2, 0.45, 0.2, 1)),
                ("Clear cache", self._clear_cache, (0.5, 0.35, 0.1, 1)),
                ("Clear ALL data", self._clear_all, (0.65, 0.1, 0.1, 1))):
            b = Button(text=text, font_size=sp(12), background_color=color)
            b.bind(on_release=cb)
            row.add_widget(b)
            self._buttons.append(b)
        self.add_widget(row)
        ex = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        for text, cb in (("Export logs (all)", self._export_logs),
                         ("Export data (zip)", self._export_data),
                         ("Open logs folder", self._open_logs)):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=cb)
            ex.add_widget(b)
        self.add_widget(ex)
        diag = Button(text="Save diagnostic report (send this if something is broken)",
                      font_size=sp(12), size_hint_y=None, height=dp(36),
                      background_color=(0.2, 0.45, 0.75, 1))
        diag.bind(on_release=self._diagnostic)
        self.add_widget(diag)
        self._status = Label(font_size=sp(11), halign="left", valign="middle",
                             size_hint_y=None, height=dp(40),
                             color=(0.6, 1, 0.6, 1))
        self._status.bind(size=lambda w, v: setattr(w, "text_size", (v[0], None)))
        self.add_widget(self._status)
        self.refresh()

    def refresh(self):
        self._label.text = f"Data folder: {app_data.get_data_dir()}"

    def _busy(self, busy):
        for b in self._buttons:
            b.disabled = busy

    # ── move ─────────────────────────────────────────────────────────────
    def _choose_folder(self, *a):
        chooser = FileChooserIconView(path=shared_storage_root(), dirselect=True)
        go = Button(text="Move data here", size_hint_y=None, height=dp(44),
                    background_color=(0.2, 0.6, 0.2, 1))
        box = BoxLayout(orientation="vertical", spacing=dp(4))
        box.add_widget(chooser)
        box.add_widget(go)
        pop = Popup(title="Move data to (a 'srboli_data' folder is created)",
                    content=box, size_hint=(0.92, 0.92))

        def _go(*_):
            folder = (chooser.selection[0] if chooser.selection
                      and os.path.isdir(chooser.selection[0]) else chooser.path)
            pop.dismiss()
            self._start_move(folder)

        go.bind(on_release=_go)
        pop.open()

    def _start_move(self, folder, use_existing=False):
        self._busy(True)
        self._status.color = (0.9, 0.9, 0.5, 1)
        self._status.text = "Moving... 0%"

        def progress(done, total):
            pct = int(100 * done / total) if total else 100
            Clock.schedule_once(lambda dt: setattr(
                self._status, "text", f"Moving... {pct}% ({done}/{total} files)"))

        def work():
            from core import daemon_ipc
            was_running = daemon_ipc.stop_and_wait()      # nothing may hold its socket open
            try:
                new = app_data.set_data_dir(folder, move_old=True,
                                            use_existing=use_existing,
                                            progress=progress)
                Clock.schedule_once(lambda dt: self._moved(new, use_existing))
            except app_data.DataDirExists as e:
                Clock.schedule_once(lambda dt, e=e: self._exists(folder, e.path))
            except app_data.MoveFailed as e:
                Clock.schedule_once(lambda dt, e=e: self._failed(e))
            except Exception as e:
                Clock.schedule_once(lambda dt, e=e: self._error(str(e)))
            finally:
                if was_running:
                    daemon_ipc.restart_service()              # on whichever folder is now current

        threading.Thread(target=work, daemon=True).start()

    def _done(self):
        self._busy(False)
        self.refresh()

    def _moved(self, new, repointed):
        self._done()
        self._status.color = (0.4, 1, 0.4, 1)
        self._status.text = (f"Now using {new}. Your old data was left where "
                             "it was. " if repointed else f"Moved to {new}. ") + \
            "Restart Srboli so every screen uses the new folder."

    def _exists(self, folder, path):
        self._done()
        self._status.text = "Nothing was moved."
        confirm_popup(
            "That folder already has data",
            f"{path}\nalready contains data. Nothing will be overwritten.\n"
            "Use the data that is there? (Your current data stays where it is.)",
            lambda: self._start_move(folder, use_existing=True),
            yes_text="Use existing data")

    def _failed(self, err):
        self._done()
        self._status.color = (1, 0.5, 0.4, 1)
        self._status.text = "Move failed. Still using the old folder, nothing lost."
        lines = "\n".join(f"{os.path.basename(p)}: {why}" for p, why in err.failures[:8])
        more = len(err.failures) - 8
        message_popup("Couldn't move everything",
                      lines + (f"\n...and {more} more" if more > 0 else ""),
                      size_hint=(0.9, 0.5))

    def _error(self, text):
        self._done()
        self._status.color = (1, 0.5, 0.4, 1)
        self._status.text = f"Not moved: {text}"

    def _open_logs(self, *a):
        from core.logs import logs_dir, open_folder
        path = logs_dir()
        if open_folder(path):
            self._status.text = f"Opened {path}"
        else:
            self._status.text = f"Logs are in: {path}"

    # ── export ───────────────────────────────────────────────────────────
    def _export(self, folders, prefix, extra=()):
        """Always answers with a popup (the status line can sit out of sight)."""
        self._status.text = "Exporting..."
        try:
            from core import export_core
            path, n = export_core.zip_folders(folders, export_core.export_dir(), prefix, extra)
        except export_core.NothingToExport as e:
            self._status.text = str(e)
            message_popup("Nothing to export", str(e), size_hint=(0.9, 0.35))
            return
        except Exception as e:
            self._status.color = (1, 0.5, 0.4, 1)
            self._status.text = f"Couldn't export: {e}"
            message_popup("Export failed", f"{e}{_phone_hint(e)}", size_hint=(0.9, 0.5))
            return
        self._status.color = (0.4, 1, 0.4, 1)
        self._status.text = f"Saved {n} files to {path}"
        message_popup("Exported", f"{n} files saved to:\n{path}", size_hint=(0.9, 0.4))

    def _diagnostic(self, *a):
        try:
            from core import diag_core, export_core
            path, n = diag_core.make_zip(export_core.export_dir())
        except Exception as e:
            message_popup("Report failed", f"{e}{_phone_hint(e)}", size_hint=(0.9, 0.5))
            return
        self._status.color = (0.4, 1, 0.4, 1)
        self._status.text = f"Saved {path}"
        message_popup("Report saved", f"{path}\n\nSend this file when reporting a "
                      "problem. It holds only logs and device/app info, no documents.",
                      size_hint=(0.9, 0.45))

    def _export_logs(self, *a):
        from core.logs import logs_dir
        import glob
        extra = glob.glob(os.path.join(app_data.get_data_dir(), "Srboli_*.log"))
        self._export([logs_dir()], "Srboli_logs", extra)

    def _export_data(self, *a):
        self._export([app_data.get_data_dir()], "Srboli_data")

    # ── clear ────────────────────────────────────────────────────────────
    def _clear_cache(self, *a):
        freed = app_data.clear_cache()
        self._status.color = (1, 0.85, 0.3, 1)
        self._status.text = f"Cache cleared, freed {freed // 1024} KB."

    def _clear_all(self, *a):
        folder = app_data.get_data_dir()
        confirm_popup(
            "Delete ALL app data?",
            "Playlists, sort rules, autosaves, documents and settings\n"
            "will be deleted. This cannot be undone.",
            lambda: confirm_popup(
                "Really delete everything?",
                f"Last chance. This permanently deletes everything in\n{folder}",
                self._do_clear_all, yes_text="Yes, delete it all"),
            yes_text="Continue")

    def _do_clear_all(self):
        from core import daemon_ipc
        was_running = daemon_ipc.stop_and_wait()     # else an orphan service keeps running
        try:
            app_data.clear_all_data()
            self._status.color = (1, 0.5, 0.5, 1)
            self._status.text = "All data cleared."
        except OSError as e:
            self._status.text = f"Couldn't clear everything: {e}"
        finally:
            if was_running:
                daemon_ipc.restart_service()
