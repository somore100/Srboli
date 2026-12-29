# screens/compressor_screen.py - Text Compressor: shorten long logs and
# repeated text. The methods are in core/compress_core.py.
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
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import compress_core as core
from core import theme
from core.open_with_core import unique_path
from core.sliders import typable
from screens.scaffold import ToolScreen

PREVIEW = 20_000        # a text box with much more than this stalls


def _row(*buttons):
    row = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
    for text, fn in buttons:
        b = Button(text=text, font_size=sp(13))
        b.bind(on_release=lambda i, f=fn: f())
        row.add_widget(b)
    return row


def _home():
    try:
        from core.android_storage import shared_storage_root
        return shared_storage_root() or os.path.expanduser("~")
    except Exception:
        return os.path.expanduser("~")


class CompressorScreen(ToolScreen):
    title = "Text Compressor"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.source = None          # the whole text, when too long for the box
        self.result = ""
        self.thread = None
        self._job = 0               # an older job's answer is thrown away

        self.input = TextInput(hint_text="A long log or text: type it, or use "
                                         "Paste or Open file", font_size=sp(12))
        self.body.add_widget(self.input)
        self.body.add_widget(_row(("Open file", self.open_file),
                                  ("Paste", self.paste), ("Clear", self.clear)))

        pick = _row(("Compress", self.compress))
        names = [name for _key, name, _about in core.METHODS]
        # "Repeated blocks" to start with: it loses nothing and shrinks real logs
        self.method = Spinner(text=dict((k, n) for k, n, _a in core.METHODS)["blocks"],
                              values=names, font_size=sp(13))
        self.method.bind(text=self._method_picked)
        pick.add_widget(self.method, index=1)
        self.body.add_widget(pick)

        self.alike_row = BoxLayout(size_hint_y=None, spacing=theme.PAD["s"])
        self.alike_label = Label(size_hint_x=None, width=dp(100), font_size=sp(12))
        self.alike = Slider(min=50, max=100, step=5, value=int(core.ALIKE * 100))
        self.alike.bind(value=self._show_alike)
        typable(self.alike_label, self.alike, "How alike (%)")
        self.alike_row.add_widget(self.alike_label)
        self.alike_row.add_widget(self.alike)
        self.body.add_widget(self.alike_row)

        self.status = Label(size_hint_y=None, height=dp(52), font_size=sp(12),
                            color=theme.MUTED, halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

        self.output = TextInput(readonly=True, font_size=sp(12),
                                hint_text="The shorter text appears here")
        self.body.add_widget(self.output)
        self.body.add_widget(_row(("Copy", self.copy), ("Save", self.save),
                                  ("Use as input", self.use_result)))
        self._show_alike()
        self._method_picked()

    def say(self, message):
        self.status.text = message

    def _method(self):
        return next(m for m in core.METHODS if m[1] == self.method.text)

    def _method_picked(self, *a):
        key, _name, about = self._method()
        shown = key in ("similar", "best")
        self.alike_row.height = dp(36) if shown else 0
        self.alike_row.opacity = 1 if shown else 0
        self.alike.disabled = not shown
        self.say(about)

    def _show_alike(self, *a):
        self.alike_label.text = f"Alike {int(self.alike.value)}%"

    # -- the text ----------------------------------------------------------
    def text(self):
        return self.source if self.source is not None else self.input.text

    def send_out(self):
        return {"text": self.result or self.source or self.input.text}

    def set_text(self, text):
        if len(text) > core.MAX_CHARS:
            self.say(f"That is too long: {core.MAX_CHARS:,} characters at most.")
            return
        self.clear()
        if len(text) <= PREVIEW:
            self.input.text = text
            return
        self.source = text
        self.input.text = text[:PREVIEW]
        self.input.readonly = True
        self.say(f"Long text: the box shows the first {PREVIEW:,} of {len(text):,} "
                 "characters. Compress uses all of it.")

    def paste(self):
        text = Clipboard.paste() or ""
        if text.strip():
            self.set_text(text)
        else:
            self.say("The clipboard has no text.")

    def clear(self):
        self._job += 1
        self.source, self.result = None, ""
        self.input.readonly = False
        self.input.text = self.output.text = ""
        self.say(self._method()[2])

    def open_file(self):
        chooser = FileChooserIconView(path=_home())
        use = Button(text="Open this file", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title="Open a text or log file", content=lay,
                    size_hint=(0.92, 0.92))

        def _use(*a):
            if chooser.selection:
                pop.dismiss()
                self.load(chooser.selection[0])

        use.bind(on_release=_use)
        pop.open()

    def load(self, path):
        try:
            if os.path.getsize(path) > core.MAX_CHARS * 4:
                self.say("That file is too big for this tool.")
                return
            with open(path, "rb") as f:
                data = f.read()
        except OSError as e:
            self.say(f"Couldn't read the file: {e}")
            return
        if b"\x00" in data[:2000]:
            self.say("That looks like a binary file, not text.")
            return
        self.set_text(data.decode("utf-8-sig", errors="replace"))

    # -- compressing -------------------------------------------------------
    def compress(self):
        text = self.text()
        if not text.strip():
            self.say("There is no text to compress.")
            return
        self._job += 1
        job, key, alike = self._job, self._method()[0], self.alike.value / 100
        self.say("Working...")

        def work():
            try:
                if key == "best":
                    result, won = core.best(text, alike)
                    note = "Best here: " + next(n for k, n, _a in core.METHODS if k == won) + ". "
                else:
                    result, note = core.compress(text, key, alike), ""
                error = None
            except Exception as e:
                result, note, error = "", "", f"Couldn't compress it: {e}"
            Clock.schedule_once(lambda dt: self._done(job, text, result, error, note))

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def _done(self, job, text, result, error, note=""):
        if job != self._job:
            return
        if not error and not result.strip():
            self.result = self.output.text = ""
            self.say("No lines like that were found.")
            return
        if error or len(result.rstrip()) >= len(text.rstrip()):
            self.result = self.output.text = ""
            self.say(error or "Nothing to shorten with this method. Try another one.")
            return
        self.result = result
        self.output.text = result[:PREVIEW]
        self.output.cursor = (0, 0)          # read it from the top
        more = " Copy and Save give all of it." if len(result) > PREVIEW else ""
        self.say(note + core.summary(text, result) + more)

    # -- the result --------------------------------------------------------
    def copy(self):
        if not self.result:
            self.say("Nothing to copy yet. Press Compress first.")
            return
        try:
            Clipboard.copy(self.result)
            self.say("Copied.")
        except Exception:
            self.say("Too long for the clipboard. Use Save.")

    def save(self):
        if not self.result:
            self.say("Nothing to save yet. Press Compress first.")
            return
        home = _home()
        folder = os.path.join(home, "Documents")
        folder = folder if os.path.isdir(folder) else home
        path = unique_path(folder, time.strftime("Compressed %Y-%m-%d %H.%M.%S.txt"))
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(self.result)
        except OSError as e:
            self.say(f"Couldn't save: {e}")
            return
        self.say(f"Saved to {path}")

    def use_result(self):
        """Run another method over the result."""
        if self.result:
            self.set_text(self.result)
