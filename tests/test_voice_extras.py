# tests/test_voice_extras.py - voice samples, and listening through pauses.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import dictation_core as d
from core import voice_prefs

for name in voice_prefs.KOKORO:
    with wave.open(voice_prefs.sample_path(name)) as w:
        assert w.getnframes() / w.getframerate() > 1, name


class Recognizer:
    def __init__(self, owner):
        self.starts, self.closed = 0, False

    def start(self):
        self.starts += 1

    def close(self):
        self.closed = True


said, done = [], []
run = d.KeepListening(Recognizer, said.append, said.append, done.append)
run.start()
run.results("first")
for _ in range(20):             # long silences never end it
    run.error(7)
    run.error(6)
run.results("second")
assert said == ["first", "second"] and not done and run.recognizer.starts == 43
run.error(2)
run.error(2)
assert not done
run.error(2)
assert done and run.recognizer.closed
run.results("late")
assert said == ["first", "second"]

denied = d.KeepListening(Recognizer, said.append, said.append, done.append)
denied.error(9)
assert denied.stopped and len(done) == 2
print("voice extras: OK")
