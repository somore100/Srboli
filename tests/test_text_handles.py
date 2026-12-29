# tests/test_text_handles.py - xvfb-run -a python3 tests/test_text_handles.py  (kivy screens.)
# Selection handles must not stay on the Window after a popup closes.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput, Selector, TextInputCutCopyPaste
from core import text_handles

text_handles.install()
text_handles.install()                      # second call must not wrap twice

def strays():
    return [w for w in Window.children if isinstance(w, (Selector, TextInputCutCopyPaste))]

ti = TextInput(text="hello world " * 20, readonly=True, use_handles=True, use_bubble=True)
p = Popup(title="t", content=ti, size_hint=(0.9, 0.9))
p.open()
for _ in range(3): Clock.tick()
ti.select_all()
ti._show_handles(0); ti._show_cut_copy_paste((10, 10), Window)
assert ti.selection_text and strays(), "setup: selection and handles should exist"
p.dismiss()
for _ in range(3): Clock.tick()
assert not strays(), strays()
assert not ti.selection_text

# strays with nothing focused are swept; a live selection elsewhere is left alone
owner = TextInput(text="x")
Window.add_widget(Selector(target=owner))
assert text_handles.clear() == 1 and not strays()
live = TextInput(text="abc"); Window.add_widget(live)
live.select_all(); Window.add_widget(Selector(target=live))
assert text_handles.clear() == 0 and len(strays()) == 1, "a live selection must keep its handle"
Window.add_widget(Selector(target=owner))                    # a stray next to it goes
assert text_handles.clear() == 1 and len(strays()) == 1
live.cancel_selection()                                      # nothing selected, not focused: now a stray
assert text_handles.clear() == 1 and not strays()
Window.remove_widget(live)
# handles whose TextInput left the screen (popup closed with a selection active)
lone = TextInput(text="x" * 50, use_handles=True)
Window.add_widget(lone); lone.select_all(); lone.focus = True
Window.add_widget(Selector(target=lone))
assert text_handles.clear() == 0                             # still on screen and focused
Window.remove_widget(lone)
assert text_handles.clear() == 1 and not strays()
print("text handles OK")
