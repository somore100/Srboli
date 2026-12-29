# screens/speech_screen.py - Speech: have text read aloud, or speak (or open a
# recording) and get it as text. The voices are in core/speech_core.py,
# recognition in core/dictation_core.py; this file only lays it out.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import subprocess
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

from app_data import get_data_dir
from core import dictation_core as dictation
from core import kokoro_core as kokoro
from core import speech_core as core
from core import theme
from core.punctuate import PAUSES, punctuate
from core.jsonio import read_json, write_json_atomic
from core import voice_prefs
from core.voice_prefs import KOKORO, SYSTEM as SYSTEM_VOICE
from core.advanced import Advanced
from core.sliders import typable
from screens.scaffold import ToolScreen


def _row(*buttons):
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
    for text, fn in buttons:
        b = Button(text=text, font_size=sp(13))
        b.bind(on_release=lambda i, f=fn: f())
        row.add_widget(b)
    return row


EXAMPLE = "This is how this voice sounds. Is it the one you want?"


class SpeechScreen(ToolScreen):
    title = "Speech"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.android = None
        if dictation.is_android():
            try:
                self.android = core.AndroidEngine()
            except Exception as e:
                print(f"Srboli speech: phone voice engine: {e}")
        self.speaker = core.Speaker((lambda: self.android) if self.android else
                                    core.default_engine)
        self.listening = None       # the running Dictation
        self._sample = None         # a voice sample being played
        self.discarded = set()      # runs whose late words are not wanted
        self.job = None             # downloading or transcribing: an Event to cancel
        tabs = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        self.tab_btns = {}
        for key, text in (("read", "Text to speech"), ("dictate", "Speech to text")):
            b = Button(text=text, font_size=sp(14))
            b.bind(on_release=lambda w, key=key: self.show_mode(key))
            tabs.add_widget(b)
            self.tab_btns[key] = b
        self.body.add_widget(tabs)
        self.input = TextInput(hint_text="Type or paste text to hear it, or press "
                                         "Dictate and speak",
                               font_size=sp(14))
        self.body.add_widget(self.input)
        self.body.add_widget(_row(("Open file", self.open_file), ("Paste", self.paste),
                                  ("Copy", self.copy), ("Clear", self.clear)))

        def column():
            box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=theme.PAD["s"])
            box.bind(minimum_height=box.setter("height"))
            return box

        self.read_box, self.dictate_box = column(), column()
        self.advanced = Advanced()

        speed = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.speed_label = Label(size_hint_x=None, width=dp(90), font_size=sp(13))
        self.speed = Slider(min=core.MIN_RATE, max=core.MAX_RATE, value=1.0,
                            step=0.1)
        self.speed.bind(value=self._show_speed)
        speed.add_widget(self.speed_label)
        speed.add_widget(self.speed)
        typable(self.speed_label, self.speed, "Speed")
        self.advanced.add(speed)
        self._show_speed()

        self.voice = None
        if kokoro.program_for():
            self.voice = Spinner(text=SYSTEM_VOICE, values=[SYSTEM_VOICE] + KOKORO,
                                 size_hint_y=None, height=dp(40), font_size=sp(13))
            self._use_voice(self._saved_voice())
            self.voice.bind(text=lambda w, v: self._voice_picked(v))
            self.read_box.add_widget(self.voice)

        if self.android:
            self.phone_voice = Spinner(text="Phone voice: loading...", values=[],
                                       size_hint_y=None, height=dp(40), font_size=sp(13))
            self.read_box.add_widget(self.phone_voice)
            threading.Thread(target=self._load_phone_voices, daemon=True).start()

        self.read_box.add_widget(_row(("Hear example", self.hear_example)))

        # what is on this device and what is still to be downloaded
        self.voice_state, self.voice_get = None, None
        if self.voice:
            row, self.voice_state, self.voice_get = self._model_row(
                lambda: self.ask_voice_download(KOKORO[0]))
            self.read_box.add_widget(row)
        if self.android:
            row, self.phone_state, _ = self._model_row(None)
            self.phone_state.text = "Phone voices: checking..."
            self.read_box.add_widget(row)

        play = _row(("Read aloud", self.play), ("Stop", self.stop))
        play.height = dp(56)
        play.children[1].font_size = sp(17)
        play.children[1].background_color = theme.ACCENT
        self.read_box.add_widget(play)
        self.read_box.add_widget(_row(("Save as a sound file", self.save_audio)))
        self.advanced.add(_row(("Save the text", self.save)))
        self.read_box.add_widget(self.advanced)

        rec = _row(("Dictate", self.dictate),
                   ("Transcribe a recording", self.open_audio))
        rec.height = dp(56)
        self.dictate_btn = rec.children[1]
        self.dictate_btn.background_color = theme.ACCENT
        self.dictate_box.add_widget(rec)
        row, self.model_state, self.model_get = self._model_row(
            None if dictation.is_android() else self.ask_download)
        self.dictate_box.add_widget(row)
        kept = (read_json(self._prefs_path(), {}) or {}).get("punctuate", True)
        self.punct_on = kept if kept == PAUSES else bool(kept)
        punct = _row(("", self.toggle_punctuation))
        self.punct_btn = punct.children[0]
        self._show_punct()
        self.dictate_box.add_widget(punct)
        self.dictate_box.add_widget(_row(("Save the text", self.save)))
        self.modes = column()
        self.body.add_widget(self.modes)
        self.status = Label(text="", size_hint_y=None, height=dp(48),
                            font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self._show_models()
        self.show_mode("read")

    def _model_row(self, get):
        """A line saying whether a model is here, with a Download button if it can be."""
        row = BoxLayout(size_hint_y=None, height=dp(36), spacing=theme.PAD["s"])
        label = Label(font_size=sp(12), halign="left", valign="middle")
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
        row.add_widget(label)
        button = None
        if get:
            button = Button(text="Download", font_size=sp(13), size_hint_x=None,
                            width=dp(100))
            button.bind(on_release=lambda w: get())
            row.add_widget(button)
        return row, label, button

    def _show_models(self):
        def state(label, button, have, name, size):
            label.text = (f"{name}: installed" if have
                          else f"{name}: not downloaded (about {size} MB)")
            if button:
                button.disabled, button.opacity = have, 0 if have else 1

        data_dir = get_data_dir()
        if self.voice_state:
            state(self.voice_state, self.voice_get, kokoro.installed(data_dir),
                  "Kokoro voices", self._kokoro_mb())
        if dictation.is_android():
            self.model_state.text = "Speech model: the phone's own, nothing to download here"
        else:
            state(self.model_state, self.model_get, dictation.has_model(data_dir),
                  "Speech model (English)", dictation.MODEL_MB)

    def _kokoro_mb(self):
        return 150 if kokoro.on_android() else kokoro.DOWNLOAD_MB

    def on_pre_enter(self, *a):
        self._show_models()     # another screen may have downloaded one

    def show_mode(self, key):
        """Text to speech, or speech to text; the text box is shared by both."""
        self.modes.clear_widgets()
        self.modes.add_widget(self.read_box if key == "read" else self.dictate_box)
        for name, b in self.tab_btns.items():
            b.background_color = theme.ACCENT if name == key else theme.button_colour()

    def send_out(self):
        return {"text": self.input.text}

    def say(self, message):
        self.status.text = message

    # -- punctuation -------------------------------------------------------
    def _prefs_path(self):
        return os.path.join(get_data_dir(), "speech", "dictation.json")

    def _show_punct(self):
        self.punct_btn.text = {
            True: "Punctuation: automatic (full stop at a pause)",
            PAUSES: "Punctuation: automatic (\"and...\" when you trail off)",
            False: "Punctuation: off (words only)"}[self.punct_on]

    def toggle_punctuation(self):
        order = [True, PAUSES, False]
        self.punct_on = order[(order.index(self.punct_on) + 1) % len(order)]
        self._show_punct()
        try:
            write_json_atomic(self._prefs_path(), {"punctuate": self.punct_on})
        except Exception as e:
            self.say(f"Couldn't keep that setting: {e}")

    # -- the phone's own voices --------------------------------------------
    def _load_phone_voices(self):
        try:
            found = self.android.voices()
        except Exception as e:
            found = []
            print(f"Srboli speech: voices: {e}")
        self._on_main(lambda: self._show_phone_voices(found))

    def _show_phone_voices(self, found):
        missing = {name for label, name in found if label.endswith("not installed")}
        self.phone_state.text = (
            "Phone voices: none reported by the phone" if not found else
            f"Phone voices: {len(found) - len(missing)} installed, "
            f"{len(missing)} not installed")
        if not found:
            self.phone_voice.text = "Phone voice: the phone's default"
            self.phone_voice.disabled = True
            return
        self.phone_voice.values = [label for label, _ in found]
        names = dict(found)
        wanted = core.saved_android_voice()
        self.phone_voice.text = next((l for l, n in found if n == wanted), "Phone voice: default")

        def picked(widget, label):
            if label in names:
                self.android.set_voice(names[label])
                if names[label] in missing:
                    self.say("That voice isn't installed. Get it in the phone's "
                             "Settings > Text-to-speech output.")
                    return
                self.say("Voice changed.")
                if self.voice and self.voice.text != SYSTEM_VOICE:
                    self.voice.text = SYSTEM_VOICE      # which plays the example
                else:
                    self.hear_example()
        self.phone_voice.bind(text=picked)

    def _show_speed(self, *a):
        self.speed_label.text = f"Speed {self.speed.value:.1f}x"

    # -- voices ------------------------------------------------------------
    def _saved_voice(self):
        return voice_prefs.saved(get_data_dir())

    def _use_voice(self, name):
        self.voice.text = name
        factory = voice_prefs.factory(get_data_dir(), name)
        if name == SYSTEM_VOICE and self.android:
            factory = lambda: self.android      # the one the phone-voice box sets
        self.speaker.set_engine(factory)

    def _voice_picked(self, name):
        if name != SYSTEM_VOICE and not kokoro.installed(get_data_dir()):
            self._quiet = True              # going back is not a pick to be heard
            self.voice.text = SYSTEM_VOICE
            self._quiet = False
            self.ask_voice_download(name)
            return
        self._use_voice(name)
        voice_prefs.save(get_data_dir(), name)
        if not getattr(self, "_quiet", False):
            self.hear_example()

    def hear_example(self):
        """One sentence in the chosen voice. The Kokoro ones come recorded."""
        self.stop_listening()
        self.speaker.stop()
        self.stop_sample()
        if self.voice and self.voice.text != SYSTEM_VOICE:
            self.play_sample(self.voice.text)
            return
        try:
            self.speaker.speak(EXAMPLE, self.speed.value,
                               on_done=lambda error: error and self._later(error))
        except Exception as e:
            self.say(str(e))

    def ask_voice_download(self, name):
        self._ask("Download the Kokoro voices?",
                  f"A more natural English voice that works offline: about "
                  f"{self._kokoro_mb()} MB from the sherpa-onnx "
                  f"project on GitHub. "
                  f"It needs a few seconds before it starts speaking.",
                  lambda: self.download_voice(name),
                  extra=("Hear sample", lambda: self.play_sample(name)))

    def play_sample(self, name):
        self.stop_sample()
        try:
            if kokoro.on_android():
                from core import kokoro_android
                player = self._sample_player = kokoro_android.AndroidPlayer()
                path = voice_prefs.sample_path(name)

                def work():
                    from jnius import detach
                    try:
                        player.play(path)
                    except Exception as e:
                        print(f"Srboli speech: sample: {e}")
                    finally:
                        detach()
                threading.Thread(target=work, daemon=True).start()
                return
            self._sample = subprocess.Popen(
                kokoro.play_command(voice_prefs.sample_path(name)),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            self.say(f"Couldn't play the sample: {e}")

    def stop_sample(self):
        if getattr(self, "_sample_player", None):
            self._sample_player.stop()
        if self._sample and self._sample.poll() is None:
            self._sample.kill()
        self._sample = None

    def download_voice(self, name):
        data_dir, shown = get_data_dir(), [None]

        def progress(what, done, total):
            state = (what, int(done * 100 / total) if total else done >> 20)
            if state != shown[0]:
                shown[0] = state
                self._later(f"Downloading the {what}... {state[1]}" + ("%" if total else " MB"))

        def work(cancel):
            kokoro.install(data_dir, progress, cancel.is_set)

            def ready(cancel):
                self.voice.text = name      # picks and remembers it
                self._show_models()
                self.say("The voice is ready. Press Read aloud.")
            return ready

        self._start_job(work)

    def play(self):
        """Reads the selected text, or everything when nothing is selected."""
        self.stop_listening()           # the microphone would hear the voice
        text = self.input.selection_text or self.input.text
        if self.voice and self.voice.text != SYSTEM_VOICE:
            self.say("Making the voice...")
        try:
            self.speaker.speak(
                text[:core.MAX_CHARS], self.speed.value,
                on_piece=lambda n, total: self._later(f"Reading {n} of {total}"),
                on_done=lambda error: self._later(error or "Finished."))
        except Exception as e:
            self.say(str(e))

    def _later(self, message):
        self._on_main(lambda: self.say(message))

    def _on_main(self, fn):
        Clock.schedule_once(lambda dt: fn())

    def stop(self):
        """Stops whatever is going on: reading, listening or a long job."""
        self.speaker.stop()
        self.stop_listening()
        if self.job:
            self.job.set()
        # after any message the worker had already queued
        self._later("Stopped.")

    # -- speech to text ----------------------------------------------------
    def add_text(self, words):
        """Put recognised words at the cursor."""
        before = self.input.text[:self.input.cursor_index()]
        words = punctuate(words, before, self.punct_on)
        if not words:
            return
        space = " " if before and not before[-1].isspace() and words[0] not in ",.?!;:\n" else ""
        self.input.insert_text(space + words)

    def dictate(self):
        if self.listening:
            self.stop_listening()
            return
        self.speaker.stop()
        if dictation.is_android():
            self._dictate_android()
            return
        if self.job or not self._ready_to_recognise():
            return
        run = dictation.Dictation(
            get_data_dir(),
            on_text=lambda words: self._on_main(
                lambda: run in self.discarded or self.add_text(words)),
            on_partial=lambda words: words and self._later(words[-80:]),
            on_done=lambda error: self._on_main(lambda: self._heard_all(run, error)))
        self.listening = run
        self.dictate_btn.text = "Stop dictating"
        self.say("Listening... speak now.")
        run.start()

    def _dictate_android(self):
        """Keeps listening through pauses; the popup only if that can't work."""
        def add(words):
            self._on_main(lambda: self.add_text(words))

        def popup():
            self._on_main(lambda: dictation.android_listen(add, self._later))

        def ready(run):
            def show():
                self.listening = run
                self.dictate_btn.text = "Stop dictating"
                self.say("Listening... pauses are fine. Press Stop dictating when done.")
            self._on_main(show)

        def done(error):
            def show():
                self.listening = None
                self.dictate_btn.text = "Dictate"
                self.say(error)
            self._on_main(show)

        dictation.android_dictate(add, lambda words: self._later(words[-80:]),
                                  done, ready, popup)

    def stop_listening(self):
        if self.listening:
            self.listening.stop()
            self.listening = None
            self.dictate_btn.text = "Dictate"

    def _heard_all(self, run, error):
        if self.listening is run:           # it ended by itself
            self.listening = None
            self.dictate_btn.text = "Dictate"
        reading = self.speaker.thread and self.speaker.thread.is_alive()
        if error or not (self.listening or reading):
            self.say(error or "Stopped listening.")

    def _ready_to_recognise(self):
        problem = dictation.engine_problem()
        if problem:
            self.say(problem)
            return False
        if not dictation.has_model(get_data_dir()):
            self.ask_download()
            return False
        return True

    def ask_download(self):
        self._ask("Download the speech model?",
                  f"Speech to text works offline, with an English model that is "
                  f"downloaded once (about {dictation.MODEL_MB} MB from alphacephei.com).",
                  self.download_model)

    def _ask(self, title, message, then, extra=None):
        lay = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        text = Label(text=message, halign="center", valign="middle")
        text.bind(size=lambda w, v: setattr(w, "text_size", v))
        lay.add_widget(text)
        pop = Popup(title=title, content=lay, size_hint=(0.9, None), height=dp(250))

        def yes():
            pop.dismiss()
            then()

        buttons = [("Download", yes), ("Not now", pop.dismiss)]
        lay.add_widget(_row(*([extra] if extra else []), *buttons))
        pop.bind(on_dismiss=lambda *a: self.stop_sample())
        pop.open()

    def _start_job(self, work):
        """work(cancelled event) -> closing message, in a thread."""
        if self.job:
            self.say("Still busy. Press Stop to cancel.")
            return
        self.job = cancel = threading.Event()

        def run():
            try:
                done = work(cancel)
            except Exception as e:
                done = str(e)
            self._on_main(lambda: done(cancel) if callable(done) else self.say(done))
            self._on_main(lambda: setattr(self, "job", None))

        threading.Thread(target=run, daemon=True).start()

    def download_model(self):
        data_dir, shown = get_data_dir(), [-1]

        def progress(done, total):
            percent = int(done * 100 / total) if total else done >> 20
            if percent != shown[0]:
                shown[0] = percent
                self._later(f"Downloading the speech model... {percent}"
                            + ("%" if total else " MB"))

        def work(cancel):
            dictation.download_model(data_dir, progress, cancel.is_set)

            def ready(cancel):
                self._show_models()
                self.say("Ready. Press Dictate and speak.")
            return ready

        self._start_job(work)

    def open_audio(self):
        if dictation.is_android():
            self.say("Recordings can be turned into text on a computer. "
                     "On the phone, use Dictate.")
        elif self._ready_to_recognise():
            self._choose("Choose a recording", self.transcribe)

    def transcribe(self, path):
        data_dir, last = get_data_dir(), [0.0]

        def progress(seconds):
            if time.monotonic() - last[0] > 0.3:
                last[0] = time.monotonic()
                self._later(f"Listening to the recording... {int(seconds)} s")

        def work(cancel):
            words = dictation.transcribe_file(data_dir, path, progress, cancel.is_set)

            def show(cancel):
                if words and not cancel.is_set():
                    self.add_text(words)
                self.say("Stopped." if cancel.is_set() else
                         "Done." if words else "No words were heard in it.")
            return show

        self.say("Reading the recording...")
        self._start_job(work)

    # -- text --------------------------------------------------------------
    def paste(self):
        text = Clipboard.paste() or ""
        if not text.strip():
            self.say("The clipboard has no text.")
            return
        self.input.insert_text(text[:core.MAX_CHARS])

    def copy(self):
        if self.input.text:
            Clipboard.copy(self.input.selection_text or self.input.text)
            self.say("Copied.")

    def _new_path(self, extension):
        home = self._home()
        folder = os.path.join(home, "Documents")
        folder = folder if os.path.isdir(folder) else home
        name = time.strftime("Speech %Y-%m-%d %H.%M.%S")
        path, n = os.path.join(folder, name + extension), 2
        while os.path.exists(path):
            path, n = os.path.join(folder, f"{name} ({n}){extension}"), n + 1
        return path

    def save_audio(self):
        """The text, spoken by the chosen voice, saved as a sound file."""
        text = self.input.selection_text or self.input.text
        if not text.strip():
            self.say("There is no text to turn into sound.")
            return
        if self.job:
            self.say("Still busy. Press Stop to cancel.")
            return
        self.stop_listening()
        path = self._new_path(".mp3")

        def done(error, saved):
            self._later(error or f"Saved to {saved}")
        try:
            self.say("Making the sound file...")
            self.speaker.export(
                text[:core.MAX_CHARS], self.speed.value, path,
                on_piece=lambda n, total: self._later(f"Making the sound file... {n} of {total}"),
                on_done=done)
        except Exception as e:
            self.say(str(e))

    def save(self):
        if not self.input.text.strip():
            self.say("There is no text to save.")
            return
        path = self._new_path(".txt")
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(self.input.text)
        except OSError as e:
            self.say(f"Couldn't save: {e}")
            return
        self.say(f"Saved to {path}")

    def clear(self):
        self.speaker.stop()
        if self.listening:
            self.discarded.add(self.listening)
        self.stop_listening()
        self.input.text = ""
        self.say("")

    def _home(self):
        try:
            from core.android_storage import shared_storage_root
            return shared_storage_root() or os.path.expanduser("~")
        except Exception:
            return os.path.expanduser("~")

    def _choose(self, title, then):
        chooser = FileChooserIconView(path=self._home())
        use = Button(text="Open this file", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title=title, content=lay, size_hint=(0.92, 0.92))

        def _use(*a):
            if chooser.selection:
                pop.dismiss()
                then(chooser.selection[0])

        use.bind(on_release=_use)
        pop.open()

    def open_file(self):
        self._choose("Open a text file", self.load)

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
        self.stop_listening()
