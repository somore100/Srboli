# tests/test_speech_export.py - punctuation, saving speech as a sound file, voice names.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, wave
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import speech_core as sc
from core.punctuate import punctuate

assert punctuate("hello there") == "Hello there."
assert punctuate("what time is it") == "What time is it?"
assert punctuate("hello comma how are you") == "Hello, how are you?"
assert punctuate("it works period i think so", before="Fine.") == "It works. I think so."
assert punctuate("and then", before="Hello,") == "and then."
assert punctuate("first line new line second line") == "First line.\nSecond line."
assert punctuate("really question mark") == "Really?"
assert punctuate("hello period", auto=False) == "hello. "[:-1]
assert punctuate("Already done.", before="x") == "Already done."
assert punctuate("") == ""
from core.punctuate import PAUSES
assert punctuate("I went home and", auto=PAUSES) == "I went home and..."
assert punctuate("and.", auto=PAUSES) == "And..."
assert punctuate("then slept", before="I went home and...", auto=PAUSES) == "then slept."
assert punctuate("I went home and") == "I went home and."

labels = sc.voice_labels([("en-us-x-iol-local", "English (United States)", False),
                          ("en-us-x-sfg-network", "English (United States)", True)])
assert labels[0][0] == "English (United States) voice 1 (iol)" and labels[0][1] == "en-us-x-iol-local"
assert labels[1][0].endswith("(sfg) - needs internet")
labels = sc.voice_labels([("en-us-x-iom-local", "English (United States)", False, True)])
assert labels[0][0].endswith("(iom) - not installed")

assert sc.render_command("spd-say", "hi", 1, "/o.wav", which=lambda n: "/x" if n == "espeak-ng" else None)[0][0] == "espeak-ng"
try:
    sc.render_command("spd-say", "hi", 1, "/o.wav", which=lambda n: None); raise AssertionError
except sc.SpeechError:
    pass
assert "-o" in sc.render_command("say", "hi", 1, "/o.wav")[0]
assert sc.render_command("sapi", "hi", 1, "C:/o.wav")[2]["SRBOLI_WAV"] == "C:/o.wav"


class Fake:
    def render(self, text, rate, path, cancelled):
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
            w.writeframes(b"\0\0" * 800)

    def stop(self): pass


with tempfile.TemporaryDirectory() as tmp:
    sp = sc.Speaker(lambda: Fake())
    out, got = os.path.join(tmp, "a.wav"), []
    sp.export("One. Two. " * 120, 1.0, out, on_done=lambda e, p: got.append((e, p)))
    sp.thread.join(20)
    assert got and got[0][0] is None and got[0][1] == out, got
    with wave.open(out) as w:
        assert w.getnframes() > 800
    # wanted .mp3 without ffmpeg: a .wav is written and reported
    sp2, got = sc.Speaker(lambda: Fake()), []
    sc.to_mp3 = lambda *a, **k: False
    sp2.export("Hello there.", 1.0, os.path.join(tmp, "b.mp3"), on_done=lambda e, p: got.append((e, p)))
    sp2.thread.join(20)
    assert got[0][1].endswith("b.wav") and os.path.isfile(got[0][1])
print("speech export: OK")
