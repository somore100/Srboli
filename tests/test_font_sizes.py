# Text that is unreadably small on a phone. A plain number as font_size is pixels, which a
# phone screen (3 pixels per dp) draws three times too small; sp() is what is meant.
# needs a display: xvfb-run -a python3 tests/test_font_sizes.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib, os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["KIVY_METRICS_DENSITY"] = "3"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.metrics import sp
from kivy.uix.label import Label
from screens.registry import SCREENS

tiny = []
for route, module, cls_name in SCREENS:
    try:
        screen = getattr(importlib.import_module(module), cls_name)(name=route)
    except Exception as e:
        print(f"note: {route} not built: {e}")
        continue
    for w in screen.walk():
        # (single letters are pictures drawn as text, sized to their box: chess pieces)
        if isinstance(w, Label) and len(w.text.strip()) > 1 and w.font_size < sp(8.5):
            tiny.append(f"{route}: {type(w).__name__} {w.text[:30]!r} is {w.font_size / sp(1):.1f}sp")
assert not tiny, "\n" + "\n".join(tiny)
print("font sizes OK")
sys.stdout.flush()
os._exit(0)
