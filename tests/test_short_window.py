# tests/test_short_window.py - a tool page too tall for the window scrolls instead of
# drawing its rows over each other; a roomy one stays as it was.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.base import EventLoop
from kivy.core.window import Window
from core import theme
from screens.sync_screen import SyncScreen

theme.install(); EventLoop.ensure_window()
def idle():
    for _ in range(30): EventLoop.idle()

Window.size = (760, 360)
sc = SyncScreen(name="sync"); Window.add_widget(sc); idle()
assert sc._page.do_scroll_y and sc.body.height > sc._page.height
kids = list(reversed(sc.body.children))
for above, below in zip(kids, kids[1:]):
    assert below.top <= above.y + 1, (above, above.y, below, below.top)      # no overlap
assert sc.body.top <= sc._holder_box.top + 1
if len(sys.argv) > 1:
    Window.screenshot(name=sys.argv[1])
Window.size = (760, 900); idle()
assert not sc._page.do_scroll_y and abs(sc.body.height - sc._page.height) < 2
print("short window OK")
