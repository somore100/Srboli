# core/media_view_core.py - what the Media Player shows: pictures, videos and sounds in
# one list, in the order they were added. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from core import image_view_core
from core.mini_player import AUDIO_EXT
from core.video_player_core import is_video

MAX_ITEMS = 500


def kind(path):
    """"picture", "video", "sound" or "" for anything else."""
    if image_view_core.is_viewable(path):
        return "picture"
    if os.path.splitext(path or "")[1].lower() in AUDIO_EXT:
        return "sound"
    return "video" if is_video(path or "") else ""


def media(paths):
    """The paths the player can show, each once, in the order given."""
    out = []
    for p in paths:
        if kind(p) and p not in out:
            out.append(p)
    return out[:MAX_ITEMS]


def mixed(paths):
    """Is there more than one kind among them?"""
    return len({kind(p) for p in paths} - {""}) > 1
