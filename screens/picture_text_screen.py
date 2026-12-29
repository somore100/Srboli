# screens/picture_text_screen.py - "Picture to Text": open a picture (or take a photo on a
# phone) and get its text, to check, copy or save.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading
import time

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput

from core import ocr_core as core
from core import theme
from screens.scaffold import ToolScreen


def _row(*buttons):
    row = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
    for text, fn in buttons:
        b = Button(text=text, font_size=sp(13))
        b.bind(on_release=lambda w, fn=fn: fn())
        row.add_widget(b)
    return row


class PictureTextScreen(ToolScreen):
    title = "Picture to Text"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.busy = False
        first = [("Open a picture", self.open_picture)]
        if core.on_android():
            first.insert(0, ("Take a photo", self.take_photo))
        self.body.add_widget(_row(*first))
        self.picture = Image(size_hint_y=None, height=0, fit_mode="contain")
        self.body.add_widget(self.picture)
        self.text = TextInput(hint_text="The text found in the picture appears here. Check it "
                                        "against the picture: reading can make mistakes.",
                              font_size=sp(14))
        self.body.add_widget(self.text)
        self.body.add_widget(_row(("Copy", self.copy), ("Save", self.save), ("Clear", self.clear)))
        self.status = Label(size_hint_y=None, height=dp(96), font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

    def say(self, message):
        self.status.text = message

    # -- getting a picture -------------------------------------------------
    def _home(self):
        if core.on_android():
            from core import android_storage
            return android_storage.shared_storage_root() or os.path.expanduser("~")
        return os.path.expanduser("~")

    def send_out(self):
        return {"text": self.text.text}

    def open_picture(self):
        chooser = FileChooserIconView(path=self._home(),
                                      filters=[lambda folder, name: name.lower().endswith(core.TYPES)])
        use = Button(text="Read this picture", size_hint_y=None, height=dp(44))
        layout = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(use)
        popup = Popup(title="Open a picture", content=layout, size_hint=(0.92, 0.92))

        def pick(*a):
            if chooser.selection:
                popup.dismiss()
                self.load(chooser.selection[0])
        use.bind(on_release=pick)
        popup.open()

    def take_photo(self):
        if not self.busy:
            core.android_take_photo(
                lambda uri: Clock.schedule_once(lambda dt: self.load(uri)),
                lambda error: Clock.schedule_once(lambda dt: self.say(error)))

    # -- reading it --------------------------------------------------------
    def load(self, source):
        """source: a picture file, or a photo's content:// address."""
        if self.busy:
            self.say("Still reading the last picture.")
            return
        shown = not source.startswith("content:")
        self.picture.source = source if shown else ""
        self.picture.height = dp(160) if shown else 0
        reader = None
        if core.on_android():
            try:
                reader = core.android_reader()
            except Exception as e:
                self.say(f"Could not start the reader: {e}")
                return
        self.busy = True
        self.say("Reading the picture...")

        def work():
            found, error = "", ""
            try:
                found = core.android_read(reader, source) if reader else core.read_file(source)
            except Exception as e:
                error = str(e)
            finally:
                if reader:
                    from jnius import detach
                    detach()
            Clock.schedule_once(lambda dt: self._read(found, error))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _read(self, found, error):
        self.busy = False
        if error:
            self.say(error)
        elif not found:
            self.say("No text was found in that picture.")
        else:
            self.text.text = found
            lines = found.count("\n") + 1
            self.say(f"Found {len(found.split())} words on {lines} lines.")

    # -- using the text ----------------------------------------------------
    def copy(self):
        if self.text.text:
            Clipboard.copy(self.text.selection_text or self.text.text)
            self.say("Copied.")

    def save(self):
        if not self.text.text.strip():
            self.say("There is no text to save.")
            return
        folder = os.path.join(self._home(), "Documents")
        folder = folder if os.path.isdir(folder) else self._home()
        name = time.strftime("Picture text %Y-%m-%d %H.%M.%S")
        path, n = os.path.join(folder, name + ".txt"), 2
        while os.path.exists(path):
            path, n = os.path.join(folder, f"{name} ({n}).txt"), n + 1
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.text.text)
            self.say(f"Saved to {path}")
        except OSError as e:
            self.say(f"Couldn't save: {e}")

    def clear(self):
        self.text.text, self.picture.source, self.picture.height = "", "", 0
        self.say("")
