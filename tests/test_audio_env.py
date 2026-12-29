# Linux sound goes to ALSA first, and SDL accepts the list as written. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core import audio_env                                    # noqa: E402


def after(env, platform="linux"):
    audio_env.prefer_alsa(env, platform)
    return env.get("SDL_AUDIODRIVER")


assert after({}) == audio_env.DRIVERS
assert after({"SDL_AUDIODRIVER": "pulseaudio"}) == audio_env.DRIVERS
assert after({"SDL_AUDIODRIVER": "pipewire"}) == audio_env.DRIVERS
assert after({"SDL_AUDIODRIVER": "dummy"}) == "dummy"
assert after({}, "win32") is None and after({"ANDROID_ARGUMENT": "x"}) is None

# the comma list: a driver that does not exist is passed over for the next one
try:
    import pygame                                             # noqa: F401
except ImportError:
    pygame = None
if pygame:
    code = "import pygame; pygame.mixer.init(); print(pygame.mixer.get_init() is not None)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         env=dict(os.environ, SDL_AUDIODRIVER="nothing,dummy"), timeout=60)
    assert out.stdout.strip().endswith("True"), (out.stdout, out.stderr[-500:])
print("audio env: OK")
