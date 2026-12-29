# The running app: a tool that fails to build shows why, removed tools are not offered,
# and several files handed over together all arrive. (kivy, needs a display)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("start and hand-over: OK (needs a display)")
    sys.exit(0)

sys.argv = ["main.py"]
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
import main                                                   # noqa: E402
from kivy.base import EventLoop                               # noqa: E402
from kivy.uix.popup import Popup                              # noqa: E402
from screens import settings_screen as st                     # noqa: E402

EventLoop.ensure_window()
window = EventLoop.window


def pump(seconds=0.6):
    end = time.time() + seconds
    while time.time() < end:
        EventLoop.idle()
        time.sleep(0.005)


def popup():
    return next((w for w in window.children if isinstance(w, Popup)), None)


def buttons():
    return {w.text: w for w in popup().walk() if hasattr(w, "on_release") and w.text}


# a screen whose constructor fails
broken = types.ModuleType("broken_tool")


class Broken(main.Screen):
    def __init__(self, **kw):
        raise OSError("data file is damaged")


broken.Broken = Broken
sys.modules["broken_tool"] = broken
screen = main.build_screen("broken", "broken_tool", "Broken")
assert screen.name == "broken"
assert any("data file is damaged" in getattr(w, "text", "") for w in screen.walk())

app = main.SrboliApp()
app.root = app.build()
window.add_widget(app.root)
pump()
folder = tempfile.mkdtemp()
files = []
for name in ("a.mp4", "b.mp4", "notes.txt"):
    files.append(os.path.join(folder, name))
    open(files[-1], "wb").close()
item = {"kind": "file", "path": files[0], "name": "a.mp4", "mime": "video/mp4",
        "more": files[1:]}

st.update_dashboard_state(removed=["file_inspector"])
app._open_external(item)
pump()
assert popup() is not None and not any("Inspect" in t for t in buttons()), list(buttons())
from screens.video_player_screen import VideoPlayerScreen     # noqa: E402
VideoPlayerScreen._start = lambda self: None                  # the files are empty
buttons()["Play in Video Player"].dispatch("on_release")
pump(2.0)
assert app.root.get_screen("video").queue.items == files[:2], app.root.get_screen("video").queue.items
st.update_dashboard_state(removed=[])
print("start and hand-over: OK")
os._exit(0)
