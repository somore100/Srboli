# Tapping the number beside a slider lets you type the value.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("typed values: skipped (needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from kivy.uix.popup import Popup                         # noqa: E402
from core import sliders                                 # noqa: E402
from screens.drawing_screen import DrawingScreen         # noqa: E402
from screens.music_screen import MusicScreen             # noqa: E402


def enter(label, text):
    pop = label.open_box()
    box = next(w for w in pop.walk() if hasattr(w, "select_all"))
    box.text = text
    next(w for w in pop.walk() if getattr(w, "text", "") == "Set").dispatch("on_release")
    Clock.tick()
    pop.dismiss(animation=False)


sc = DrawingScreen(name="drawing")
enter(sc.size_label, "23")
assert sc.canvas_w.brush == 23 and sc.size_label.text == "Size 23"
enter(sc.size_label, "900")                              # never past the slider's end
assert sc.size_slider.value == 40
enter(sc.size_label, "lots")                             # not a number: nothing changes
assert sc.size_slider.value == 40

music = MusicScreen(name="music")
enter(music.vol_label, "37,5%")
assert abs(music.vol_slider.value - 0.375) < 1e-6 and music.vol_label.text == "38%"
from core import music_prefs                             # noqa: E402
assert abs(music_prefs.load_volume() - 0.375) < 0.01

from kivy.uix.slider import Slider                       # noqa: E402
plain = Slider(min=0, max=1, value=0.5)
shown = sliders.number_label(plain, "Opacity", scale=100, unit="%")
assert shown.text == "50%"
enter(shown, "12")
assert abs(plain.value - 0.12) < 1e-6 and shown.text == "12%"


class Touch:
    def __init__(self, pos, button="left"):
        self.pos, self.button = pos, button


shown.size, shown.pos = (48, 30), (100, 100)
assert shown.dispatch("on_touch_down", Touch((110, 110), "scrolldown")) in (False, None)
assert not any(isinstance(w, Popup) for w in Window.children)
assert shown.dispatch("on_touch_down", Touch((110, 110)))
assert any(isinstance(w, Popup) for w in Window.children)

# every screen that had a slider still builds, with its number
from screens.registry import SCREENS                     # noqa: E402
import importlib                                         # noqa: E402
for route in ("shape_gen", "image_tools", "color_picker", "text_editor", "compressor", "converter",
              "speech", "sticker", "cursor_overlay"):
    mod, cls = next((m, c) for r, m, c in SCREENS if r == route)
    screen = getattr(importlib.import_module(mod), cls)(name=route)
from screens.color_picker import pick_color              # noqa: E402
pick_color("x", "#336699", lambda c: None)
print("typed values: OK")
sys.stdout.flush()
os._exit(0)
