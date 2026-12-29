# core/voice_prefs.py - which voice was picked in Speech, for every screen that
# reads aloud.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from core import kokoro_core as kokoro
from core import speech_core
from core.jsonio import read_json, write_json_atomic

SYSTEM = "System voice"
KOKORO = [f"Kokoro: {name}" for name in kokoro.VOICES]


def _path(data_dir):
    return os.path.join(data_dir, "speech", "voice.json")


def saved(data_dir):
    """The picked voice; the system one if the pick is no longer installed."""
    data = read_json(_path(data_dir), {})
    name = data.get("voice") if isinstance(data, dict) else None
    return name if name in KOKORO and kokoro.installed(data_dir) else SYSTEM


def save(data_dir, name):
    write_json_atomic(_path(data_dir), {"voice": name})


def sample_path(name):
    """A recording of the voice saying one sentence; comes with the app."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(here, "voice_samples", f"{KOKORO.index(name)}.wav")


def factory(data_dir, name):
    """For speech_core.Speaker."""
    if name == SYSTEM:
        return speech_core.default_engine
    number = KOKORO.index(name)
    if kokoro.on_android():
        from core import kokoro_android
        return lambda: kokoro_android.AndroidKokoroEngine(data_dir, number)
    return lambda: kokoro.KokoroEngine(data_dir, number)
