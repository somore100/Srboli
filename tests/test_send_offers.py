# "Send to" for text, folders and files: every screen that offers something has the button,
# and every tool offered really receives it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib
import os
import sys
import tempfile
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("send offers: skipped (needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.clock import Clock                             # noqa: E402
from kivy.core.window import Window                      # noqa: E402
from kivy.uix.popup import Popup                         # noqa: E402
from PIL import Image                                    # noqa: E402
from screens import send_to                              # noqa: E402
from screens.registry import SCREENS                     # noqa: E402


def tick(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        Clock.tick()
        time.sleep(0.01)


def make(route):
    mod, cls = next((m, c) for r, m, c in SCREENS if r == route)
    return getattr(importlib.import_module(mod), cls)(name=route)


def close():
    for w in list(Window.children):
        if isinstance(w, Popup):
            w.dismiss(animation=False)


senders = ["picture_text", "text_workbench", "compressor", "speech", "script_mode", "text_editor",
           "full_editor", "explorer", "disk_space", "backup", "file_sorter", "sync",
           "fast_transfer", "sticker", "volumes", "gallery", "device_share"]
for route in senders:
    screen = make(route)
    data = screen.send_out()
    assert set(data) <= {"files", "text", "folder"}, (route, data)
    assert any(getattr(w, "text", "") in ("Send to", "Send text") for w in screen.walk()) \
        or route == "text_editor", route          # the editor's is on its File tab

folder = tempfile.mkdtemp()
Image.new("RGB", (40, 30), (9, 9, 9)).save(os.path.join(folder, "p.png"))
with open(os.path.join(folder, "n.txt"), "w") as f:
    f.write("note")

got = {r for r, _a, _t, _v in send_to.offers({"folder": folder, "text": "hi"}, "backup")}
assert "backup" not in got and {"explorer", "file_sorter", "sync", "compressor"} <= got, got
assert send_to.offers({"folder": "", "text": "  ", "files": ["/nope"]}) == []

for route, _a, _t in send_to.TEXT_TARGETS:
    screen = make(route)
    send_to._hand_over(screen, "text", "some words", route)
    tick()
    if route == "learn":
        assert any("some words" in getattr(w, "text", "") for p in Window.children
                   for w in p.walk())
    else:
        assert screen.send_out()["text"] == "some words", route
        send_to._hand_over(screen, "text", "other words", route)   # asks before replacing
        assert screen.send_out()["text"] == "some words", route
    close()

checks = {
    "explorer": lambda s: s.folder, "disk_space": lambda s: s.path_in.text,
    "file_sorter": lambda s: s._source_folder, "backup": lambda s: s.source,
    "sync": lambda s: s.a, "fast_transfer": lambda s: s._source,
    "gallery": lambda s: s._sources[-1],
}
for route, _a, _t in send_to.FOLDER_TARGETS:
    screen = make(route)
    send_to._hand_over(screen, "folder", folder, route)
    tick()
    if route in checks:
        assert os.path.realpath(checks[route](screen)) == os.path.realpath(folder), (route, checks[route](screen), folder)
    elif route == "converter":
        assert len(screen._files) == 2
    else:
        assert screen.paths, route
    close()

sm_screen = make("speech")
from kivy.uix.screenmanager import ScreenManager         # noqa: E402
manager = ScreenManager()
manager.add_widget(sm_screen)
assert send_to.offer(sm_screen) is not None               # nothing yet: says so
close()
sm_screen.input.text = "hello"
menu = send_to.offer(sm_screen)
assert any(getattr(w, "text", "") == "Shrink it in Text Compressor" for w in menu.walk())
print("send offers: OK")
sys.stdout.flush()
os._exit(0)
