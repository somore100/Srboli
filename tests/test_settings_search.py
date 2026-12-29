# The search box above Settings, and the icons in the pickers' list view.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("settings search: OK (needs a display)")
    sys.exit(0)

from kivy.base import EventLoop                               # noqa: E402
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
import core.pathbar as pb                                     # noqa: E402
pb.install()
from kivy.uix.filechooser import FileChooserListView          # noqa: E402
from kivy.uix.image import Image                              # noqa: E402
import screens.settings_screen as st                          # noqa: E402

EventLoop.ensure_window()


def pump(seconds=0.4):
    end = time.time() + seconds
    while time.time() < end:
        EventLoop.idle()
        time.sleep(0.005)


screen = st.SettingsScreen(name="settings")
EventLoop.window.add_widget(screen)
screen.on_pre_enter()
pump()
finder = screen._finder
before = finder.scroll.scroll_y
finder.box.text = "BACKGROUND SERVICE"          # capitals don't matter
pump()
assert finder.hits and finder.count.text.startswith("1 / "), finder.count.text
assert finder.scroll.scroll_y < before, "did not scroll to it"
hit = finder.hits[0]
_x, y = hit.to_window(*hit.pos)
_sx, sy = finder.scroll.to_window(*finder.scroll.pos)
assert sy - 1 <= y <= sy + finder.scroll.height, (y, sy, finder.scroll.height)
finder.go(1)
finder.box.text = "zzzz"
assert finder.count.text == "none" and not finder.hits
finder.box.text = ""
assert finder.count.text == ""
assert finder._key(None, ord("f"), 0, "f", ["ctrl"]) and finder.box.focus
screen.on_pre_leave()
EventLoop.window.remove_widget(screen)
assert st.load_settings()["file_list_icons"] is True

folder = tempfile.mkdtemp()
os.makedirs(os.path.join(folder, "sub"))
open(os.path.join(folder, "a.mp4"), "w").close()
for on in (True, False):
    pb.LIST_ICONS = lambda on=on: on
    chooser = FileChooserListView(path=folder)
    EventLoop.window.add_widget(chooser)
    pump()
    nodes = [n for n in chooser.layout.ids.treeview.root.nodes if hasattr(n, "path")]
    icons = [n for n in nodes if any(isinstance(c, Image) for c in n.children[0].children)]
    assert len(nodes) >= 2 and len(icons) == (len(nodes) if on else 0), (on, len(nodes), len(icons))
    EventLoop.window.remove_widget(chooser)
print("settings search: OK")
