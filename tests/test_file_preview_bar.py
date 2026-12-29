# tests/test_file_preview_bar.py - xvfb-run -a python3 tests/test_file_preview_bar.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile, time
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
import core.pathbar as pb
pb.install()
import kivy.uix.filechooser as fc

def tick(n=4):
    for _ in range(n): EventLoop.idle()

d = tempfile.mkdtemp()
from PIL import Image
Image.new("RGB", (400, 200), "blue").save(os.path.join(d, "a.png"))
open(os.path.join(d, "b.txt"), "w").write("hello preview\nline two\n")
box = BoxLayout(orientation="vertical", size=Window.size)
chooser = fc.FileChooserIconView(path=d)
box.add_widget(chooser)
Window.add_widget(box); tick(8)
bars = [w for w in box.children if isinstance(w, pb.PreviewBar)]
assert len(bars) == 1, box.children
bar = bars[0]
assert box.children.index(bar) == box.children.index(chooser) - 1          # directly under the list
assert bar.height == 0                                                      # nothing highlighted: no room taken

chooser.selection = [os.path.join(d, "b.txt")]; tick()
assert bar.height > 0 and "hello preview" in bar._lab.text and bar._img.width == 0, bar._lab.text
chooser.selection = [os.path.join(d, "a.png")]; tick()
for _ in range(60):
    tick(2); time.sleep(0.05)
    if bar._img.width: break
assert bar._img.width > 0 and bar._img.texture is not None                  # the thumbnail arrived
chooser.selection = [os.path.join(d, "b.txt")]; tick()
assert bar._img.width == 0                                                  # and goes away for a text file
pb.PREVIEW_ON = lambda: False
chooser.selection = [os.path.join(d, "a.png")]; tick()
assert bar.height == 0                                                      # the setting turns it off
print("file preview bar OK")
