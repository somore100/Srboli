# tests/test_phone_text_layout.py - xvfb-run -a python3 tests/test_phone_text_layout.py  (kivy screens.)
# Learn text must be sp-sized (it came out tiny), and Math Steps gives the steps room while typing.
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.core.window import Window
Window.size = (360, 740)
from kivy.clock import Clock
from kivy.metrics import sp
from screens import learn_screen as ls
from screens.math_steps_screen import MathStepsScreen

lb = ls._wrap_label("hello", 14)
assert abs(lb.font_size - sp(14)) < 0.01, lb.font_size
assert abs(ls._wrap_label("hello").font_size - sp(15)) < 0.01       # the default is 15 sp too

sc = MathStepsScreen(name="m")
Window.add_widget(sc); sc.size = Window.size; Window.canvas.ask_update()
for _ in range(5): Clock.tick()
before = sc._sv.height
sc._enable(True)                       # the step box is only usable once a problem is started
h_prac, h_info = sc._prac.height, sc.info.height
assert h_prac > 0 and h_info > 0
sc.step_in.focus = True
for _ in range(5): Clock.tick()
assert sc._prac.height == 0 and sc.info.height == 0 and sc._prac.disabled
assert sc._sv.height > before, (before, sc._sv.height)             # the steps list got taller
sc.step_in.focus = False
for _ in range(5): Clock.tick()
assert sc._prac.height == h_prac and sc.info.height == h_info and not sc._prac.disabled
assert abs(sc._sv.height - before) < 1
print("phone text layout OK")
