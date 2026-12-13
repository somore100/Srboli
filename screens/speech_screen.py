# screens/speech_screen.py - Speech: paste or open text and have it read aloud.
# The voices are in core/speech_core.py; this file only lays it out.

import os

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput

from core import speech_core as core
from core import theme
from screens.scaffold import ToolScreen


def _row(*buttons):
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
    for text, fn in buttons:
        b = Button(text=text, font_size=sp(13))
        b.bind(on_release=lambda i, f=fn: f())
        row.add_widget(b)
    return row


class SpeechScreen(ToolScreen):
    title = "Speech"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.speaker = core.Speaker()
        self.input = TextInput(hint_text="Paste or type the text to read aloud",
                               font_size=sp(14))
        self.body.add_widget(self.input)

        speed = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.speed_label = Label(size_hint_x=None, width=dp(90), font_size=sp(13))
        self.speed = Slider(min=core.MIN_RATE, max=core.MAX_RATE, value=1.0,
                            step=0.1)
        self.speed.bind(value=self._show_speed)
        speed.add_widget(self.speed_label)
        speed.add_widget(self.speed)
        self.body.add_widget(speed)
        self._show_speed()

        self.body.add_widget(_row(("Read aloud", self.play), ("Stop", self.stop)))
        self.body.add_widget(_row(("Open text file", self.open_file),
                                  ("Paste", self.paste), ("Clear", self.clear)))
        self.status = Label(text="", size_hint_y=None, height=dp(48),
                            font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

    def say(self, message):
        self.status.text = message

    def _show_speed(self, *a):
        self.speed_label.text = f"Speed {self.speed.value:.1f}x"

    def play(self):
        """Reads the selected text, or everything when nothing is selected."""
        text = self.input.selection_text or self.input.text
        try:
            self.speaker.speak(
                text[:core.MAX_CHARS], self.speed.value,
                on_piece=lambda n, total: self._later(f"Reading {n} of {total}"),
                on_done=lambda error: self._later(error or "Finished."))
        except Exception as e:
            self.say(str(e))

    def _later(self, message):
        Clock.schedule_once(lambda dt: self.say(message))

    def stop(self):
        self.speaker.stop()
        # after any message the worker had already queued
        self._later("Stopped.")

    def paste(self):
        text = Clipboard.paste() or ""
        if not text.strip():
            self.say("The clipboard has no text.")
            return
        self.input.insert_text(text[:core.MAX_CHARS])

    def clear(self):
        self.speaker.stop()
        self.input.text = ""
        self.say("")

    def open_file(self):
        start = os.path.expanduser("~")
        try:
            from core.android_storage import shared_storage_root
            start = shared_storage_root() or start
        except Exception:
            pass
        chooser = FileChooserIconView(path=start)
        use = Button(text="Open this file", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title="Open a text file", content=lay, size_hint=(0.92, 0.92))

        def _use(*a):
            if chooser.selection:
                pop.dismiss()
                self.load(chooser.selection[0])

        use.bind(on_release=_use)
        pop.open()

    def load(self, path):
        try:
            with open(path, "rb") as f:
                data = f.read(core.MAX_CHARS * 4 + 1)
        except OSError as e:
            self.say(f"Couldn't read the file: {e}")
            return
        if b"\x00" in data[:2000]:
            self.say("That looks like a binary file, not text.")
            return
        text = data.decode("utf-8", errors="replace")
        self.speaker.stop()
        self.input.text = text[:core.MAX_CHARS]
        cut = " (only the beginning, it is very long)" if len(text) > core.MAX_CHARS else ""
        self.say(f"Opened {os.path.basename(path)}{cut}.")

    def on_leave(self, *a):
        self.speaker.stop()
