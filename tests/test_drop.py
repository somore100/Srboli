# Dropped files go to the open picker, the tool on screen, or the "Send to..." list;
# and a picker's search does not follow into the next folder.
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
    print("drop: skipped (needs a display)")
    sys.exit(0)

from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen, ScreenManager

import core.pathbar
core.pathbar.install()
from kivy.core.window import Window                      # noqa: E402
from kivy.uix.filechooser import FileChooserIconView     # noqa: E402
from core import drop                                    # noqa: E402
from screens import send_to                              # noqa: E402


class Takes(Screen):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.got = []

    def add(self, paths):
        self.got += paths

    def add_path(self, path):
        self.got.append(path)


def tick(n=20):
    for _ in range(n):
        Clock.tick()


top = tempfile.mkdtemp()
sub = os.path.join(top, "sub")
os.mkdir(sub)
song = os.path.join(sub, "song.mp3")
open(song, "w").close()

sm = ScreenManager()
for name in ("volumes", "converter", "other"):
    sm.add_widget(Takes(name=name))

sm.current = "volumes"
assert drop.handle(sm, [sub]) == "screen" and sm.current_screen.got == [sub]
sm.current = "converter"
assert drop.handle(sm, [sub]) == "screen" and sm.current_screen.got == [song]
shown = []
real, send_to.open_menu = send_to.open_menu, lambda m, p, exclude="": shown.append(p) or True
sm.current = "other"
assert drop.handle(sm, [song]) == "menu" and shown == [[song]]
assert drop.handle(sm, [os.path.join(top, "gone")]) == "nothing"
send_to.open_menu = real

# many files arrive one by one and are handled together
sm.current = "volumes"
sm.current_screen.got = []
c = drop.Collector(sm)
c.dropped(Window, song.encode(), 0, 0)
c.dropped(Window, sub.encode(), 0, 0)
c._run(0)
assert sm.current_screen.got == [song, sub]

# an open picker goes there; its search is dropped on the way
box = BoxLayout(orientation="vertical", size=(800, 600))
chooser = FileChooserIconView(path=top)
box.add_widget(chooser)
Window.add_widget(box)
tick()
bar = chooser._search
bar.show()
bar._input.text = "sub"
chooser._query = "sub"
assert drop.handle(sm, [sub]) == "picker" and chooser.path == sub
assert bar._input.text == "" and chooser._query == ""
Window.remove_widget(box)
print("drop: OK")
