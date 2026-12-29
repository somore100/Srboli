# tests/test_refresher_core.py - python3 tests/test_refresher_core.py  (no Kivy)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import refresher_core as rc

class Scr:
    def __init__(self, **flags):
        self.__dict__.update(flags); self.events = []
    def dispatch(self, ev): self.events.append(ev)

class SM:
    def __init__(self, names, current="dashboard"):
        self.s = {n: Scr() for n in names}; self.current = current
    def has_screen(self, n): return n in self.s
    def get_screen(self, n): return self.s[n]
    def remove_widget(self, w):
        for k, v in list(self.s.items()):
            if v is w: del self.s[k]

# plan: background tools and busy screens are kept, work tools only by "everything"
loaded = ["minesweeper", "music", "text_editor", "chess", "spin", "cleanup"]
scr = {"chess": Scr(_busy=True)}
unload, kept = rc.plan(loaded, scr)
assert unload == ["minesweeper", "spin"], unload
reasons = dict(kept)
assert reasons["music"] and reasons["cleanup"] and reasons["text_editor"] and "busy" in reasons["chess"]
unload, kept = rc.plan(loaded, scr, everything=True)
assert set(unload) == {"minesweeper", "text_editor", "chess", "spin"}
assert {r for r, _ in kept} == {"music", "cleanup"}      # background tools survive even then

# unload: removes screens, lets them stop timers, never the open one
sm = SM(["minesweeper", "spin", "chess"], current="spin")
a = sm.s["minesweeper"]
assert rc.unload(sm, ["minesweeper", "spin", "gone"]) == ["minesweeper"]
assert not sm.has_screen("minesweeper") and sm.has_screen("spin")
assert a.events == ["on_pre_leave", "on_leave"]

# whole job + the plain-language summary
sm = SM(["minesweeper", "music", "text_editor"])
rep = rc.refresh(sm, ["minesweeper", "music", "text_editor", "chess"], caches=False)
assert rep["unloaded"] == ["minesweeper"] and sm.has_screen("music") and sm.has_screen("text_editor")
txt = rc.describe({"before": 300 * 2**20, "after": 250 * 2**20, "unloaded": ["a", "b"],
                   "kept": [("music", "may be playing")], "cache_bytes": 5 * 2**20})
assert "freed 50 MB" in txt and "Unloaded 2" in txt and "Cleared 5 MB" in txt and "music (may be playing)" in txt
assert "nothing more" in rc.describe({"before": 100, "after": 100, "unloaded": [], "kept": []})
assert "No idle tools" in rc.describe({"unloaded": [], "kept": []})

# numbers
m = rc.own_memory()
assert m is None or m > 1_000_000
d = rc.device_memory()
assert d is None or (d[0] >= d[1] > 0)
print("refresher core OK")
