# tests/test_cursor_x11.py - the experimental Linux cursor overlay (needs a display; kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import cursor_core as cc

assert not cc.experimental("win32", {"DISPLAY": ":0"}) and not cc.experimental("darwin", {"DISPLAY": ":0"})
assert cc.experimental("linux", {"DISPLAY": ":0"}) and not cc.experimental("linux", {})
assert cc.clean({})["try_linux"] is False and cc.clean({"try_linux": True})["try_linux"] is True
if not (sys.platform.startswith("linux") and os.environ.get("DISPLAY")):
    print("cursor x11 SKIP")
    sys.exit(0)
from core import cursor_x11 as x
for shape in cc.SHAPES:
    cfg = cc.clean({"shape": shape, "size": 56, "thickness": 4})
    rects = x.mask_rects(cfg)
    n = cc.canvas_size(cfg)
    assert rects and all(0 <= r[0] and r[0] + r[2] <= n and 0 <= r[1] < n for r in rects), shape
ring = x.mask_rects(cc.clean({"shape": "ring", "size": 56, "thickness": 4}))
mid = cc.canvas_size(cc.clean({"size": 56, "thickness": 4})) // 2
assert not any(a <= mid < a + w for a, y, w, h in ring if y == mid)      # a ring is hollow

# really run it against the display: the window follows the pointer and cuts itself to shape
import ctypes
log = []
cc.save(dict(cc.clean({}), try_linux=True, quit=False, visible=True))
d = x.X11()
d.x.XWarpPointer.argtypes = [ctypes.c_void_p] + [ctypes.c_ulong] * 2 + [ctypes.c_int] * 2 + [ctypes.c_uint] * 2 + [ctypes.c_int] * 2
d.x.XWarpPointer(d.display, 0, d.root, 0, 0, 0, 0, 300, 200)
d.x.XFlush(d.display)
assert d.pointer()[:2] == (300, 200)
assert x.run(log.append, max_ms=700) == 0, log
assert log[0].startswith("started"), log
# in the middle: the window sits on the screen's centre wherever the pointer is
import tkinter as tk
cc.save(dict(cc.clean({}), try_linux=True, quit=False, visible=True, centre=True, shape="crosshair"))
seen, destroy = [], tk.Tk.destroy


def measure(root):
    root.update_idletasks()
    seen.append((root.winfo_rootx() + root.winfo_width() // 2, root.winfo_rooty() + root.winfo_height() // 2))
    destroy(root)


tk.Tk.destroy = measure
assert x.run(log.append, max_ms=700) == 0, log
tk.Tk.destroy = destroy
assert seen == [d.centre()], (seen, d.centre())
print("cursor x11 OK")
