# core/audio_env.py - which way sound goes on a Linux computer. No Kivy.
#
# The SDL2 that Kivy brings can wait for ever for PulseAudio's list of devices, with the
# whole window locked (seen on Pop!_OS: "Srboli is not responding" on opening a song).
# ALSA reaches the same sound server without asking, so it goes first. This has to run
# before anything starts sound.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import sys

DRIVERS = "alsa,pulseaudio"                  # SDL tries them in this order
# asked for by some desktops: PulseAudio is what hangs, and these builds have no PipeWire
_REPLACE = ("", "pulse", "pulseaudio", "pipewire")


def prefer_alsa(env, platform=None):
    platform = platform or sys.platform
    if not platform.startswith("linux") or "ANDROID_ARGUMENT" in env \
            or "ANDROID_STORAGE" in env:
        return
    if env.get("SDL_AUDIODRIVER", "") in _REPLACE:
        env["SDL_AUDIODRIVER"] = DRIVERS
