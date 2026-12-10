# tests/test_media_notify.py - Music Player media notification: logic + the Android
# wrapper with a fake bridge (no phone needed). No display needed.
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import media_notify_core as mn
from core import android_media as am

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

s = mn.snapshot("song.mp3", True, False, 12.3, 200)
check("snapshot", s == {"title": "song.mp3", "state": "playing", "pos_ms": 12300, "dur_ms": 200000}, s)
check("paused / stopped states", mn.snapshot("a", True, True, 0, 0)["state"] == "paused"
      and mn.snapshot("a", False, False, 0, 0)["state"] == "stopped")
check("empty title gets a name", mn.snapshot("", True, False, 0, 0)["title"] == "Srboli Music")
# when to re-post
check("first play posts", mn.needs_update(None, s))
check("nothing playing, nothing posted", not mn.needs_update(None, mn.snapshot("a", False, False, 0, 0)))
later = dict(s, pos_ms=s["pos_ms"] + 5000)
check("normal progress does not re-post", not mn.needs_update(s, later, elapsed=5.0))
check("a seek re-posts", mn.needs_update(s, dict(s, pos_ms=150000), elapsed=0.5))
check("pause re-posts", mn.needs_update(s, dict(s, state="paused")))
check("new track re-posts", mn.needs_update(s, dict(s, title="next.mp3")))
paused = dict(s, state="paused")
check("paused, time passing: no re-post", not mn.needs_update(paused, paused, elapsed=30))
# button -> player method
check("pause while playing", mn.command("pause", s) == ("_toggle_pause", ()))
check("play while paused resumes", mn.command("play", paused) == ("_toggle_pause", ()))
check("play while stopped starts", mn.command("play", dict(s, state="stopped")) == ("_play_current", ()))
check("play while playing: nothing", mn.command("play", s) is None)
check("pause while paused: nothing", mn.command("pause", paused) is None)
check("toggle", mn.command("playpause", s) == ("_toggle_pause", ()))
check("next / prev", mn.command("next", s) == ("_next_track", ()) and mn.command("prev", s) == ("_prev_track", ()))
check("seek", mn.command("seek:65000", s) == ("_seek_to", (65.0,)))
check("bad seek / unknown ignored", mn.command("seek:xx", s) is None and mn.command("dance", s) is None)

# the wrapper: off Android it never touches Java
mc = am.MediaControls(lambda a: None, android=False)
check("desktop: show is a quiet no-op", mc.show(s) is False)
mc.clear()

# with a fake bridge it posts only on real changes and clears on stop
calls = []
class FakeBridge:
    def update(self, *a): calls.append(("update",) + a)
    def stop(self): calls.append(("stop",))
mc = am.MediaControls(lambda a: None, android=True)
mc._ok, mc._bridge = True, FakeBridge()
mc.show(s); mc.show(later, 5.0); mc.show(dict(later, state="paused"), 0.1)
check("posted twice (play, then pause)", [c[0] for c in calls] == ["update", "update"]
      and calls[0][1:] == ("song.mp3", True, 12300, 200000) and calls[1][2] is False, calls)
mc._ok = True
mc.show(mn.snapshot("song.mp3", False, False, 0, 200))
check("stopping removes the notification", calls[-1] == ("stop",) and mc.last is None, calls)
# a Java failure never escapes
class Broken:
    def update(self, *a): raise RuntimeError("java says no")
    def stop(self): raise RuntimeError("no")
mc = am.MediaControls(lambda a: None, android=True)
mc._ok, mc._bridge = True, Broken()
check("failures are swallowed", mc.show(s) is False)
mc.clear()
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
