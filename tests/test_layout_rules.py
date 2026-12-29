# needs kivy and a display (xvfb-run -a)
# The layout check flags what a person would: a capped text box beside empty space,
# and button text shrunk until it is hard to read.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from core import theme
from core.checks import layout

EventLoop.ensure_window()
theme.install()


def ticks():
    for _ in range(8):
        Clock.tick()


def page(box_height):
    root = BoxLayout(orientation="vertical", size_hint=(None, None), size=(800, 600))
    box = TextInput(hint_text="Links") if box_height is None else TextInput(
        hint_text="Links", size_hint_y=None, height=box_height)
    root.add_widget(box)
    if box_height is not None:
        root.add_widget(BoxLayout())
    Window.add_widget(root)
    ticks()
    return root


bad = page(dp(110))
found = layout.cramped_boxes(bad, ticks)
assert [k for k, _ in found] == ["cramped-box"], found
assert bad.children[-1].text == "", "the sample text was left in"
Window.remove_widget(bad)
good = page(None)                       # takes all the room: nothing to say
assert layout.cramped_boxes(good, ticks) == []
Window.remove_widget(good)

tiny = Button(text="a label far too long for this little button " * 2, size_hint=(None, None),
              size=(dp(120), dp(40)), font_size=sp(13))
Window.add_widget(tiny)
ticks()
tiny.width = dp(118)
ticks()
assert "tiny-text" in [k for k, _ in layout.inspect(tiny, Window.size)]
print("layout rules OK")
sys.stdout.flush()
os._exit(0)
