# tests/test_drawing_screen.py - xvfb-run -a python3 tests/test_drawing_screen.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tempfile
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)     # pages are kept: not in yours
from kivy.core.window import Window
from screens.drawing_screen import DrawingScreen

class T:
    def __init__(self, x, y): self.pos = (x, y); self.x, self.y = x, y; self.grab_current = None
    def grab(self, w): self.grab_current = w
    def ungrab(self, w): self.grab_current = None

sc = DrawingScreen()
Window.add_widget(sc); sc.size = Window.size; Window.canvas.ask_update()
from kivy.clock import Clock
for _ in range(5): Clock.tick()
c = sc.canvas_w
assert c.width > 100 and c.height > 100, (c.size,)
x, y = c.x + 50, c.y + 50
t = T(x, y); c.on_touch_down(t)
t.pos = (x + 40, y + 10); c.on_touch_move(t); c.on_touch_up(t)
d = c.drawing
assert len(d.strokes) == 1 and len(d.strokes[0]["points"]) == 2
assert d.strokes[0]["points"][0] == (50, c.height - 50)           # top-left based
sc.set_tool("rect"); sc.toggle_fill(); assert c.filled
t2 = T(x + 100, y + 100); c.on_touch_down(t2); t2.pos = (x + 160, y + 140); c.on_touch_move(t2); c.on_touch_up(t2)
assert len(d.strokes) == 2 and d.strokes[1]["filled"]
sc.set_tool("eraser"); sc.set_color((255, 0, 0)); assert c.tool == "brush"
sc.undo(); assert len(d.strokes) == 1 and not sc.redo_btn.disabled
sc.redo(); sc.clear(); assert d.is_empty() and "Cleared" in sc.status.text
sc.undo(); assert not d.is_empty()
sc.bg_sp.text = "Black"; assert d.bg == (0, 0, 0)
sc.save(); assert "Saved:" in sc.status.text, sc.status.text
sc.size_slider.value = 20; assert c.brush == 20
# stays inside the panel, zooms, pans
from kivy.uix.stencilview import StencilView
assert isinstance(c, StencilView), "strokes must be clipped to the panel"
sc.clear(); sc.zoom_by(2); assert c.zoom == 2 and "200" in sc.zoom_label.text
p0 = c.to_pic(c.x + 60, c.y + 60); w0 = c.to_widget(*p0)
assert abs(w0[0] - (c.x + 60)) < 1e-6 and abs(w0[1] - (c.y + 60)) < 1e-6   # view maths round-trips
sc.toggle_hand(); n = len(d.strokes); before = c.pan
t3 = T(c.x + 100, c.y + 100); c.on_touch_down(t3); t3.pos = (c.x + 130, c.y + 100); c.on_touch_move(t3); c.on_touch_up(t3)
assert len(d.strokes) == n, (len(d.strokes), n, c.hand)
assert abs(c.pan[0] - min(0, before[0] + 30)) < 1e-6 and c.pan[1] == before[1], (before, c.pan)
sc.toggle_hand(); sc.zoom_fit(); assert c.zoom == 1 and c.pan == (0, 0)
print("drawing screen OK")

# straight lines: Shift (or the button) joins to the last point; Ctrl keeps 15 degree steps
sc.bg_sp.text = "White"; sc.set_tool("brush"); sc.new_page(); d = c.drawing
assert sc.page_label.text == "Page 2/2" and d.is_empty() and len(sc.pages) == 2
def stroke(a, b=None):
    t = T(*a); c.on_touch_down(t)
    if b:
        t.pos = b; c.on_touch_move(t)
    c.on_touch_up(t)
stroke((c.x + 20, c.y + 20), (c.x + 60, c.y + 30))
c._keys = lambda: ["shift"]
stroke((c.x + 200, c.y + 90))
s = d.strokes[-1]["points"]
assert len(s) == 2 and s[0] == d.strokes[0]["points"][-1] and s[1] == c.to_pic(c.x + 200, c.y + 90), s
c._keys = lambda: ["shift", "ctrl"]
stroke((c.x + 300, c.y + 95))
(x0, y0), (x1, y1) = d.strokes[-1]["points"]
assert abs(y1 - y0) < 1e-6 and x1 > x0, d.strokes[-1]
c._keys = lambda: []
sc.toggle_straight(); stroke((c.x + 100, c.y + 200), (c.x + 110, c.y + 220))
assert len(d.strokes[-1]["points"]) == 2 and d.strokes[-1]["points"][0] == (x1, y1)
sc.toggle_straight(); sc.set_tool("rect"); c._keys = lambda: ["ctrl"]
stroke((c.x + 10, c.y + 100), (c.x + 90, c.y + 120))
(x0, y0), (x1, y1) = d.strokes[-1]["points"]
assert abs(abs(x1 - x0) - abs(y1 - y0)) < 1e-6
c._keys = lambda: []
sc.show_page(0); assert c.drawing is sc.pages[0] and sc.page_label.text == "Page 1/2"
sc.save_pdf(); assert "Saved 2 page(s)" in sc.status.text, sc.status.text
path = sc.status.text.split(": ", 1)[1]
assert open(path, "rb").read(4) == b"%PDF"
sc.show_page(1); sc.delete_page(); assert sc.delete_btn.text == "Tap again" and len(sc.pages) == 2
sc.delete_page(); assert len(sc.pages) == 1 and sc.page_label.text == "Page 1/1"
print("drawing pages and straight lines OK")
