# tests/test_speech.py - no display needed for the core; no sound is made.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import speech_core as core

assert core.chunks("") == [] and core.chunks(" \n ") == []
assert core.chunks("One. Two!\nThree", 100) == ["One. Two! Three"]
assert core.chunks("One. Two. Three.", 10) == ["One. Two.", "Three."]
assert core.chunks("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]
long = "word " * 500
assert all(len(c) <= core.CHUNK for c in core.chunks(long))
assert " ".join(core.chunks(long)).split() == long.split()

# text never becomes a command line option or part of a script
nasty = '-C "; rm -rf ~ $(x)'
argv, data = core.command("spd-say", nasty, 1.0)
assert argv[-2:] == ["--", nasty] and data is None
for kind in ("espeak-ng", "say", "sapi"):
    argv, data = core.command(kind, nasty, 9)
    assert data == nasty and not any(nasty in a for a in argv), kind
assert core.command("spd-say", "a", 0.5)[0][3] == "-50"

have = {"espeak-ng"}
assert core.desktop_kind("Linux", lambda n: n in have) == "espeak-ng"
assert core.desktop_kind("Linux", lambda n: None) is None


class Fake:
    def __init__(self, fail=False):
        self.said, self.stops, self.fail = [], 0, fail
        self.gate = threading.Event()
        self.gate.set()

    def say(self, text, rate, cancelled):
        self.gate.wait(5)
        if self.fail:
            raise core.SpeechError("no voice")
        self.said.append(text)

    def stop(self):
        self.stops += 1


fake, pieces, done = Fake(), [], []
s = core.Speaker(lambda: fake)
s.speak("Hello. " * 100, on_piece=lambda n, t: pieces.append((n, t)),
        on_done=done.append)
s.thread.join(5)
assert done == [None] and len(fake.said) == len(pieces) > 1

# stop: nothing more is said and nothing more is reported
fake, done = Fake(), []
fake.gate.clear()
s = core.Speaker(lambda: fake)
s.speak("Hello. " * 100, on_done=done.append)
s.stop()
fake.gate.set()
s.thread.join(5)
assert len(fake.said) <= 1 and done == [] and fake.stops

done = []
s = core.Speaker(lambda: Fake(fail=True))
s.speak("Hi", on_done=done.append)
s.thread.join(5)
assert done == ["no voice"]

# a real process is cut off by stop()
engine = core.CommandEngine("say")
engine._popen = lambda argv, **kw: __import__("subprocess").Popen(
    [sys.executable, "-c", "import time; time.sleep(30)"], **kw)
t = threading.Thread(target=engine.say, args=("hi", 1.0, lambda: False))
errors = []
threading.excepthook = lambda a: errors.append(a)
t.start()
for _ in range(100):
    if engine._proc:
        break
    threading.Event().wait(0.02)
engine.stop()
t.join(5)
assert not t.is_alive()

# the screen (skipped without a display)
if os.environ.get("DISPLAY"):
    import tempfile
    from screens.speech_screen import SpeechScreen

    scr = SpeechScreen()
    fake = Fake()
    scr.speaker = core.Speaker(lambda: fake)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("From a file.")
    scr.load(f.name)
    assert scr.input.text == "From a file."
    scr.play()
    scr.speaker.thread.join(5)
    assert fake.said == ["From a file."]
    with open(f.name, "wb") as b:
        b.write(b"\x00\x01")
    scr.load(f.name)
    assert "binary" in scr.status.text
    os.unlink(f.name)
    scr.input.text = ""
    scr.play()
    assert "no text" in scr.status.text

    # each model says whether it is here; Download only shows for a missing one
    from core import dictation_core, kokoro_core
    for have, words in ((False, "not downloaded"), (True, "installed")):
        dictation_core.has_model = kokoro_core.installed = lambda d, have=have: have
        scr._show_models()
        assert words in scr.model_state.text and scr.model_get.disabled is have
        if scr.voice:
            assert words in scr.voice_state.text and scr.voice_get.disabled is have

    # the phone's voices are counted, and the missing ones named as such
    from kivy.uix.spinner import Spinner
    _, scr.phone_state, _ = scr._model_row(None)
    scr.phone_voice = Spinner()
    scr._show_phone_voices([("English voice 1", "a"), ("English voice 2 - not installed", "b")])
    assert scr.phone_state.text == "Phone voices: 1 installed, 1 not installed"

print("speech: OK")
