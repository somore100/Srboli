# core/music_speed.py - playing faster or slower on computers. pygame cannot change speed,
# so ffmpeg writes a copy at the new speed (the pitch stays) into a temporary folder.
# Phones change speed inside PlayerService instead. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import atexit
import os
import shutil
import subprocess
import tempfile

from core.converter_core import find_ffmpeg

SPEEDS = (1.0, 1.25, 1.5, 2.0, 0.5, 0.75)
_dir, _made = [None], {}
KEEP = 2                        # copies kept: the one playing and the one before


def label(speed):
    return f"{speed:g}x"


def following(speed):
    return SPEEDS[(SPEEDS.index(speed) + 1) % len(SPEEDS)] if speed in SPEEDS else 1.0


def render(path, speed):
    """The file to load for this speed: the original at 1x. Raises RuntimeError."""
    if speed == 1.0:
        return path
    key = (path, speed)
    if key in _made and os.path.isfile(_made[key]):
        return _made[key]
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("Changing speed needs ffmpeg.")
    if _dir[0] is None:
        _dir[0] = tempfile.mkdtemp(prefix="srboli_speed_")
        atexit.register(shutil.rmtree, _dir[0], True)
    handle, out = tempfile.mkstemp(suffix=".wav", dir=_dir[0])
    os.close(handle)
    done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", path, "-vn",
                           "-filter:a", f"atempo={speed}", "-c:a", "pcm_s16le", out],
                          capture_output=True)
    if done.returncode:
        os.remove(out)
        raise RuntimeError("ffmpeg could not change the speed of this file.")
    while len(_made) >= KEEP:
        old = _made.pop(next(iter(_made)))
        if os.path.isfile(old):
            os.remove(old)
    _made[key] = out
    return out
