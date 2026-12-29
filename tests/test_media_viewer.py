# The Media Player: pictures, videos and sounds in one list, offered when several files
# are handed over together. (kivy)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import media_view_core as core                      # noqa: E402
from core import open_with_core as owc                        # noqa: E402

folder = tempfile.mkdtemp()
pic, pic2, snd, txt = (os.path.join(folder, n) for n in ("a.png", "b.png", "c.wav", "d.txt"))
from PIL import Image                                         # noqa: E402
import wave                                                   # noqa: E402
Image.new("RGB", (40, 30), "red").save(pic)
Image.new("RGB", (30, 40), "blue").save(pic2)
with wave.open(snd, "wb") as w:
    w.setnchannels(1), w.setsampwidth(2), w.setframerate(8000), w.writeframes(b"\0\0" * 8000)
open(txt, "w").close()

assert core.media([pic, txt, snd, pic]) == [pic, snd]
assert core.mixed([pic, snd]) and not core.mixed([pic, pic2])


def item(*paths):
    return {"kind": "file", "path": paths[0], "name": os.path.basename(paths[0]),
            "mime": "", "more": list(paths[1:])}


def routes(it):
    return [r for r, _a, _t in owc.choices(it)]


assert routes(item(pic, snd))[0] == "media_viewer"            # different kinds: together first
assert routes(item(txt, pic, snd))[0] == "media_viewer"
assert routes(item(pic, pic2))[:2] == ["image_viewer", "media_viewer"]
assert "media_viewer" not in routes(item(pic)) and "media_viewer" not in routes(item(pic, txt))
assert owc.taken("media_viewer", item(txt, pic, snd)) == [pic, snd]

from kivy.clock import Clock                                  # noqa: E402
from screens.media_viewer_screen import MediaViewerScreen     # noqa: E402


def pump(seconds=0.5):
    end = time.time() + seconds
    while time.time() < end:
        Clock.tick()
        time.sleep(0.01)


s = MediaViewerScreen(name="media_viewer")
s.open_path(pic, snd, pic2)
pump()
assert s.files == [pic, snd, pic2] and s.index == 0
assert s.area.picture.texture.size == (40, 30) and s.play_btn.disabled
s.step(1)
pump(1.0)
assert s.current == snd and not s.play_btn.disabled and s.bar.height > 0
s.toggle_list()
assert len(s.list_box.children) == 3
s.remove(1)                                                   # the one playing: the next shows
pump()
assert s.files == [pic, pic2] and s.current == pic2 and s.sound is None
assert os.path.isfile(snd)
s.step(1)
assert s.current == pic                                       # round to the start
s.add([snd, pic])
assert s.files == [pic, pic2, snd]
s.clear()
assert s.files == [] and s.current is None and s.prev_btn.disabled
print("media viewer: OK")
