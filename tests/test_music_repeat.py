# tests/test_music_repeat.py - needs a display (it imports screens.music_screen)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from screens.music_screen import next_index, REPEAT_ORDER

assert next_index("all", 0, 3) == 1 and next_index("all", 2, 3) == 0     # loops the list
assert next_index("one", 1, 3) == 1                                      # same track again
assert next_index("off", 0, 3) == 1 and next_index("off", 2, 3) is None  # stops at the end
assert next_index("all", None, 3) is None and next_index("all", 0, 0) is None
assert REPEAT_ORDER[0] == "all"                                          # the old AutoNext behaviour stays the default
print("music repeat OK")

# Android: the playlist goes to PlayerService (a fake here) and the screen mirrors it
from screens.music_screen import MusicScreen
from core.android_player import AndroidPlayer
ms = MusicScreen(name="music")
assert ms._android is False                      # desktop: pygame / no Android player
calls = []
class FakeMP:
    def __init__(s): s.pos = 5000
    def getCurrentPosition(s): return s.pos
    def getDuration(s): return 200000
class FakeSvc:
    player = None; queueIndex = 0; paused = False; ended = False; lastError = ""
    ACTION_TOGGLE, ACTION_NEXT, ACTION_PREV, ACTION_STOP = "T", "N", "P", "S"
    ACTION_SEEK, ACTION_VOLUME = "K", "V"
    @classmethod
    def playQueue(c, ctx, paths, i, rep, vol): calls.append(("play", list(paths), i, rep)); c.player = FakeMP(); c.queueIndex = i
    @classmethod
    def send(c, ctx, a, v): calls.append((a, v))
    @classmethod
    def setRepeat(c, r): calls.append(("repeat", r))
ms._ap = AndroidPlayer(android=True, svc=FakeSvc, ctx=object())
ms._ap._asked = True
ms._android = True
ms.playlist = ["/m/a.mp3", "/m/b.mp3", "/m/c.mp3"]
ms._select_and_play(1)
assert calls[-1] == ("play", ms.playlist, 1, "all") and ms.playing and ms.track_label.text == "b.mp3"
ms._android_tick()
assert ms.timeline.max == 200 and ms.time_label.text == "0:05"
FakeSvc.queueIndex = 2; ms._android_tick()       # the service moved on by itself
assert ms.current_index == 2 and ms.track_label.text == "c.mp3"
ms._toggle_pause(); assert calls[-1] == ("T", 0) and ms.paused
ms._seek_to(42); assert calls[-1] == ("K", 42000)
ms._cycle_repeat(); assert calls[-1] == ("repeat", "one")
FakeSvc.player = None; ms._android_tick()        # Stop pressed in the notification
assert not ms.playing and ms.time_label.text == "Stopped"
print("music android backend OK")
