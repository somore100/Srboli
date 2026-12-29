# tests/test_video_player_core.py - the Video Player's queue, rename and delete.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import video_player_core as core
from core import open_with_core as ow

d = tempfile.mkdtemp()
for n in ("b.MP4", "a.mkv", "notes.txt", "c.webm"):
    open(os.path.join(d, n), "w").write(n)
q = core.Queue()
assert q.current is None and q.step(1) is None
assert q.add([d]) == 3 and [os.path.basename(p) for p in q.items] == ["a.mkv", "b.MP4", "c.webm"]
assert q.add([d, os.path.join(d, "notes.txt")]) == 0
assert q.step(-1) is None and q.index == 0 and q.step(1).endswith("b.MP4")
open(os.path.join(d, "taken.MP4"), "w").write("t")
assert not q.rename("taken")[0] and not q.rename("x/y")[0] and not q.rename("")[0]
ok, _ = q.rename("holiday")
assert ok and q.current.endswith("holiday.MP4") and os.path.isfile(q.current)

core.trash = lambda p: (os.remove(p), "the trash")[1]      # never touch the real trash
assert q.delete()[0] and q.current.endswith("c.webm") and len(q.items) == 2
assert q.delete()[0] and q.current.endswith("a.mkv")
assert q.delete()[0] and q.current is None and not q.delete()[0]

item = {"kind": "file", "name": "clip.mp4", "mime": "video/mp4"}
assert ow.plan(item) == ("video", "play")
got = [c[0] for c in ow.choices(item)]              # the converter only where ffmpeg is
assert got[:2] == ["video", "sticker"] and got[-1] == "file_inspector", got
q = core.Queue()
q.items, q.index = ["a", "b", "c"], 2
q.remove(0)
assert q.items == ["b", "c"] and q.current == "c"
q.remove(1)
assert q.current == "b"
q.remove(5)
q.remove(0)
assert q.items == [] and q.current is None
print("video player core OK")
