# tests/test_android_player.py - the Music Player's Android backend with a fake
# PlayerService (no phone needed). No display needed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import android_player as ap
from core import android_media

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

check("percent", ap.to_percent(0.5) == 50 and ap.to_percent(2) == 100 and ap.to_percent("x") == 80)

class MP:
    def getCurrentPosition(s): return 61500
    def getDuration(s): return 180000
class Svc:
    player = None; queueIndex = 3; paused = False; ended = True; lastError = ""
st = ap.read_state(Svc)
check("nothing loaded", st["playing"] is False and st["ended"] and st["index"] == 3, st)
Svc.player = MP(); Svc.paused = True
st = ap.read_state(Svc)
check("playing state", st["playing"] and st["paused"] and st["pos"] == 61.5 and st["dur"] == 180, st)

p = ap.AndroidPlayer(android=False)
check("desktop: unavailable, quiet", not p.available and p.play(["a"], 0) is False
      and p.toggle() is False and p.state() is None)

sent = []
class Fake:
    player = None; queueIndex = 0; paused = False; ended = False; lastError = ""
    ACTION_TOGGLE, ACTION_NEXT, ACTION_PREV, ACTION_STOP = "T", "N", "P", "S"
    ACTION_SEEK, ACTION_VOLUME = "K", "V"
    @staticmethod
    def playQueue(ctx, paths, i, rep, vol): sent.append(("play", paths, i, rep, vol))
    @staticmethod
    def send(ctx, a, v): sent.append((a, v))
    @staticmethod
    def setRepeat(r): sent.append(("rep", r))
p = ap.AndroidPlayer(android=True, svc=Fake, ctx="ctx")
p._asked = True
p.play(("x.mp3", "y.mp3"), 1, "bogus", 0.3)
check("play sends the list, bad repeat becomes all", sent[-1] == ("play", ["x.mp3", "y.mp3"], 1, "all", 0.3), sent)
p.toggle(); p.next(); p.prev(); p.stop(); p.seek(12.25); p.set_volume(0.42); p.set_repeat("off")
check("commands", sent[1:] == [("T", 0), ("N", 0), ("P", 0), ("S", 0), ("K", 12250), ("V", 42), ("rep", "off")], sent)
class Broken(Fake):
    @staticmethod
    def send(ctx, a, v): raise RuntimeError("java")
check("Java errors never escape", ap.AndroidPlayer(android=True, svc=Broken, ctx=1).toggle() is False)

# Gallery Sorter's Android helpers live in core/android_media.py (once overwritten by mistake)
check("android_media helpers present", all(hasattr(android_media, n) for n in
                                          ("view_file", "video_meta", "video_frame_jpeg")))
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
