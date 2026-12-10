# tests/test_music_repeat.py - needs a display (it imports screens.music_screen)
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

# media notification buttons reach the player, and the screen reports its state
from screens.music_screen import MusicScreen
ms = MusicScreen(name="music")
called = []
for name in ("_toggle_pause", "_next_track", "_prev_track", "_play_current", "_stop"):
    setattr(ms, name, (lambda n: lambda *a: called.append(n))(name))
ms.playlist, ms.current_index, ms.playing, ms.paused = ["/x/song.mp3"], 0, True, False
snap = ms._media_snapshot()
assert snap["title"] == "song.mp3" and snap["state"] == "playing", snap
for a in ("pause", "next", "prev", "play"):
    ms._do_media_action(a)
assert called == ["_toggle_pause", "_next_track", "_prev_track"], called   # play while playing: nothing
ms.shutdown()
print("music media controls OK")
