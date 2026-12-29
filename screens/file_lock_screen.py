# screens/file_lock_screen.py - "File Lock": a password on a single file, to send or store
# it. The format and the encryption are core/vault_core.py, the same the vault uses.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.uix.widget import Widget

from core import vault_bio as bio
from core import vault_core as V
from core import vault_crypto as vc
from screens.scaffold import ToolScreen
from screens.vault_screen import _btn, _popup, _secret, _text, pick_files


class FileLockScreen(ToolScreen):
    title = "File Lock"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.busy = False
        body = self.body
        self.status = _text("", 13, 60, color=(0.95, 0.85, 0.55, 1))
        missing = vc.available()
        if missing:
            body.add_widget(_text(missing))
            body.add_widget(Widget())
            return
        body.add_widget(_text("Lock a single file with a password, to send or store it. You get "
                              f"a {V.EXT} copy; the original stays. Whoever opens it needs "
                              "Srboli and the password. A forgotten password cannot be "
                              "recovered."))
        body.add_widget(_btn("Lock a file", lambda: pick_files(
            "Lock which file?", "Lock this file",
            lambda p: self.ask_password(p[0], True), multi=False), 54, primary=True))
        body.add_widget(_btn("Open a locked file", lambda: pick_files(
            "Open which file?", "Open this file", lambda p: self.ask_password(p[0], False),
            filters=["*" + V.EXT], multi=False), 54))
        body.add_widget(self.status)
        body.add_widget(Widget())

    def say(self, message):
        self.status.text = message

    def run(self, work):
        """work() off the screen's thread; it returns the file it wrote."""
        if self.busy:
            return
        self.busy = True
        self.say("Working...")

        def finish(path, error):
            self.busy = False
            if error is None:
                bio.scan_media(path)
                self.say(f"Saved as {path}")
            elif isinstance(error, V.WrongKey):
                self.say("That is not right. Check it and try again.")
            else:
                self.say(str(error))

        def job():
            try:
                path, error = work(), None
            except Exception as e:
                path, error = None, e
            Clock.schedule_once(lambda dt: finish(path, error))
            vc.leave()
        vc.prepare()
        threading.Thread(target=job, daemon=True).start()

    def ask_password(self, path, locking):
        first = _secret("Password")
        second = _secret("The same password again") if locking else None
        note = _text("", 13, 30, color=(0.95, 0.85, 0.55, 1))

        def go():
            if locking and first.text != second.text:
                note.text = "The two passwords differ."
                return
            password = first.text
            fn = V.encrypt_file if locking else V.decrypt_file
            pop.dismiss()
            self.run(lambda: fn(path, password))
        pop = _popup(os.path.basename(path),
                     [first] + ([second] if locking else []) +
                     [note, _btn("Lock it" if locking else "Open it", go, primary=True),
                      _btn("Cancel", lambda: pop.dismiss(), 40)])
        pop.open()
        return pop
