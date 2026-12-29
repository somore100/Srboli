# tests/test_dictation.py - no microphone, model or network needed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import os
import sys
import tempfile
import threading
import types
import wave
import zipfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import dictation_core as d

assert d.recorder_command(lambda n: n == "parec")[0] == "parec"
assert d.recorder_command(lambda n: n == "arecord")[0] == "arecord"
assert d.recorder_command(lambda n: None) is None


class Rec:
    """Stands in for Vosk: every non-empty block is one word."""
    def __init__(self):
        self.words = []

    def AcceptWaveform(self, data):
        self.words.append(f"w{len(self.words) + 1}")
        return len(self.words) % 2 == 0

    def Result(self):
        text = " ".join(self.words[-2:])
        return '{"text": "%s"}' % text

    def PartialResult(self):
        return '{"partial": "%s"}' % self.words[-1]

    def FinalResult(self):
        return '{"text": "%s"}' % (self.words[-1] if len(self.words) % 2 else "")


real_recognizer = d._recognizer
d._recognizer = lambda data_dir, rate: Rec()


class Mic:
    def __init__(self, blocks):
        self.blocks, self.closed = list(blocks), False

    def read(self):
        return self.blocks.pop(0) if self.blocks else b""

    def close(self):
        self.closed = True


def listen(mic):
    said, done = [], []
    run = d.Dictation("x", said.append, lambda w: None, done.append, lambda: mic)
    run.start()
    run.thread.join(5)
    return said, done


mic = Mic([b"ab"] * 3)
assert listen(mic) == (["w1 w2", "w3"], [None]) and mic.closed
said, done = listen(Mic([]))
assert said == [] and "no sound" in done[0]

with tempfile.TemporaryDirectory() as tmp:
    # a stereo WAV is read without ffmpeg
    path = os.path.join(tmp, "a.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x01\x00\x02\x00" * d.BLOCK * 3)
    rate, blocks = d._wav_blocks(path)
    got = list(blocks)
    assert rate == 8000 and len(got) == 3 and got[0] == b"\x01\x00" * d.BLOCK
    assert d.transcribe_file(tmp, path) == "w1 w2\nw3"
    d._recognizer = real_recognizer

    # the model download: checked, unpacked, and nothing left behind
    zip_path = os.path.join(tmp, "m.zip")
    with zipfile.ZipFile(zip_path, "w") as z:
        z.writestr(f"{d.MODEL_NAME}/am/final.mdl", "model")
    url = Path(zip_path).as_uri()
    good = hashlib.sha256(Path(zip_path).read_bytes()).hexdigest()
    data = os.path.join(tmp, "data")
    for bad in ({"sha256": "0" * 64}, {"sha256": good, "cancelled": lambda: True}):
        try:
            d.download_model(data, url=url, **bad)
            raise AssertionError(bad)
        except d.DictationError:
            pass
        assert not d.has_model(data) and os.listdir(os.path.join(data, "speech")) == []
    seen = []
    d.download_model(data, lambda a, b: seen.append((a, b)), url=url, sha256=good)
    assert d.has_model(data) and seen[-1][0] == seen[-1][1]
    assert os.listdir(os.path.join(data, "speech")) == [d.MODEL_NAME]

# the screen (skipped without a display)
if os.environ.get("DISPLAY"):
    from screens.speech_screen import SpeechScreen

    from kivy.clock import Clock

    scr = SpeechScreen()
    Clock.tick()                    # an undrawn text box takes no typing
    scr.punct_on = False
    scr.add_text("hello")
    scr.add_text("world")
    assert scr.input.text == "hello world"
    scr.clear()
    scr.punct_on = True
    scr.add_text("hello there")
    scr.add_text("how are you")
    assert scr.input.text == "Hello there. How are you?", scr.input.text

    class Run:
        def stop(self):
            pass

    run = scr.listening = Run()
    scr.clear()
    assert run in scr.discarded and scr.listening is None

print("dictation: OK")
