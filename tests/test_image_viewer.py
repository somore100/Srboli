# The Image Viewer: order in a folder, opening, stepping, rotating, zoom; and which shared
# files are opened where they lie. needs kivy and a display for the screen part
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import image_view_core as v                         # noqa: E402
from core import open_with_core as owc                        # noqa: E402

MB = 1024 ** 2
assert owc.wants_original("a.jpg", "image/jpeg", 10, 200 * MB)
assert owc.wants_original("a.mp4", "video/mp4", 300 * MB, 200 * MB)
assert not owc.wants_original("a.mp4", "video/mp4", 100 * MB, 200 * MB)
assert not owc.wants_original("a.txt", "text/plain", 300 * MB, 200 * MB)
assert owc.storage_path("/mnt/user/0/emulated/0/DCIM/a.mp4") == "/storage/emulated/0/DCIM/a.mp4"
assert owc.storage_path("/storage/1A2B/a.mp4") == "/storage/1A2B/a.mp4"
assert owc.storage_path("socket:[123]") == "" and owc.storage_path("/data/data/x/a") == ""
assert owc.copy_limit(10 * 1024 * MB, 200 * MB) == 2048 * MB
assert owc.copy_limit(900 * MB, 200 * MB) == 400 * MB and owc.copy_limit(50 * MB, 200 * MB) == 200 * MB
assert owc.plan({"kind": "file", "name": "a.jpg", "mime": "image/jpeg"})[0] == "image_viewer"
shared = os.path.join("/x", v.SHARED_COPIES, "a.jpg")
assert v.siblings(shared) == [shared]

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("image viewer: OK (screen part needs a display)")
    sys.exit(0)

from kivy.base import EventLoop                               # noqa: E402
EventLoop.ensure_window()
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from PIL import Image                                         # noqa: E402
from screens.image_viewer_screen import ImageViewerScreen     # noqa: E402

folder = tempfile.mkdtemp()
Image.new("RGB", (400, 200), "red").save(os.path.join(folder, "p2.png"))
exif = Image.Exif()
exif[274] = 6                                                 # a phone photo, on its side
Image.new("RGB", (400, 200), "blue").save(os.path.join(folder, "p10.jpg"), exif=exif)
with open(os.path.join(folder, "p11.png"), "wb") as f:
    f.write(b"not a picture")


def pump(cond=lambda: False, seconds=5):
    end = time.time() + seconds
    while not cond() and time.time() < end:
        EventLoop.idle()
        time.sleep(0.01)


s = ImageViewerScreen(name="image_viewer")
EventLoop.window.add_widget(s)
assert s.prev_btn.disabled
s.open_path(os.path.join(folder, "p2.png"))
pump(lambda: "1 of 3" in s.info.text)
assert "400x200" in s.info.text and tuple(s.area.picture.texture.size) == (400, 200), s.info.text
s.step(1)
pump(lambda: "2 of 3" in s.info.text)
assert tuple(s.area.picture.texture.size) == (200, 400), s.area.picture.texture.size
s.rotate()
pump(seconds=0.2)
assert s.area.turn == 90 and s.area.picture.width == s.area.height
s.step(1)
pump(lambda: "Can't show" in s.info.text)
assert s.area.picture.texture is None and s.area.turn == 0
s.step(1)
pump(lambda: "1 of 3" in s.info.text)
assert s.path.endswith("p2.png")
middle = s.area.center
s.area.zoom(3, middle)
assert s.area.scatter.scale == 3
s.area.zoom(0, middle)
assert s.area.scatter.scale == 1
print("image viewer: OK")
