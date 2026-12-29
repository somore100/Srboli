# The bar above every file picker: clickable path, three shapes by width, "More" on a phone.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("picker bar: skipped (needs a display)")
    sys.exit(0)
import time                                              # noqa: E402
import core.pathbar as pb                                # noqa: E402
pb.install()
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from kivy.metrics import dp                              # noqa: E402
from kivy.uix.boxlayout import BoxLayout                 # noqa: E402
from kivy.uix.filechooser import FileChooserIconView     # noqa: E402


def tick(sec=0.4):
    end = time.time() + sec
    while time.time() < end:
        Clock.tick()
        time.sleep(0.01)


top = tempfile.mkdtemp()
sub = os.path.join(top, "one", "two")
os.makedirs(sub)
open(os.path.join(sub, "a.txt"), "w").close()

steps = pb.crumbs_for(sub, top)
assert [n for n, _ in steps] == ["Home", "one", "two"] and steps[-1][1] == sub
assert pb.crumbs_for(sub, "/nowhere")[0][1] == os.path.abspath(os.sep)

box = BoxLayout(orientation="vertical", size_hint=(None, None), size=(dp(1200), 700))
chooser = FileChooserIconView(path=sub)
box.add_widget(chooser)
Window.add_widget(box)
tick(1.0)
bar = next(w for w in box.children if isinstance(w, pb.PathBar))
assert bar._status.text == "two  -  1 item", bar._status.text

for width, shape in ((1200, "wide"), (700, "mid"), (360, "narrow"), (1200, "wide"), (360, "narrow")):
    box.width = dp(width)
    tick()
    assert bar._shape == shape, (width, bar._shape)
    shown = [w for w in bar._row.children + bar._chips.children + bar._ctl.children
             if w.get_parent_window() and hasattr(w, "text")]
    for w in shown:
        assert w.width >= dp(30), (shape, w.text, w.width)
    assert (bar._mode_btn.parent is None) == (shape == "narrow")
    assert (bar._view_btn.parent is None) == (shape == "narrow")

pop = bar._more()
assert "Paste a path" in [w.text for w in pop.content.children]
pop.dismiss()

# a step of the path goes there; "Edit" swaps in the text box and back
crumbs = [w for w in bar._crumbs._row.children if type(w).__name__ != "Label"]
next(w for w in crumbs if w.text == "one").dispatch("on_release")
tick()
assert chooser.path == os.path.dirname(sub)
bar._go_pressed()
tick()
assert bar._input.parent is bar._slot and bar._go_btn.text == "Go"
bar._input.text = sub
bar._go_pressed()
tick()
assert chooser.path == sub and bar._input.parent is None and bar._go_btn.text == "Edit"

bar._open(os.path.join(top, "gone"))
assert "Not found" in bar._status.text
print("picker bar: OK")
