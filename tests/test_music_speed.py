# Music at other speeds: a copy of the right length, and positions kept in song time.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import sys
import tempfile
import wave
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import music_speed as m                        # noqa: E402

assert m.following(1.0) == 1.25 and m.following(0.75) == 1.0 and m.following(3) == 1.0
assert m.label(1.0) == "1x" and m.label(1.25) == "1.25x"
assert m.render("/nowhere.mp3", 1.0) == "/nowhere.mp3"
if not shutil.which("ffmpeg"):
    print("music speed: OK (no ffmpeg here)")
    sys.exit(0)
song = os.path.join(tempfile.mkdtemp(), "s.wav")
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=4", song], check=True)


def seconds(path):
    with wave.open(path) as w:
        return w.getnframes() / w.getframerate()


made = []
for speed, want in ((2.0, 2.0), (0.5, 8.0), (1.25, 3.2)):
    made.append(m.render(song, speed))
    assert abs(seconds(made[-1]) - want) < 0.2, (speed, seconds(made[-1]))
assert m.render(song, 1.25) == made[-1] and not os.path.exists(made[0])   # old copies go
try:
    m.render(__file__, 2.0)
    raise SystemExit("made sound out of text")
except RuntimeError:
    pass
print("music speed: OK")
