# Fixes from the phone test of 5.82. needs a display: xvfb-run -a python3 tests/test_dec20.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from PIL import Image
from core import android_storage, compress_core, open_with_core, qr_core

assert android_storage.friendly("/storage/emulated/0/Download") == "Phone storage > Download"
assert android_storage.friendly("/home/a/x") == "/home/a/x"

log = "".join(f"12:00:{i:02d} error: disk {i} full\nretrying\n" for i in range(30))
result, won = compress_core.best(log)
assert won in compress_core.BEST_OF and compress_core.compress(log, "best") == result
assert all(len(result) <= len(compress_core.compress(log, k)) for k in compress_core.BEST_OF)

names = [r for r, _a, _l in open_with_core.choices({"kind": "file", "name": "a.mp4", "mime": "video/mp4"})]
assert names[0] == "video" and "sticker" in names and "converter" in names, names
names = [r for r, _a, _l in open_with_core.choices({"kind": "file", "name": "a.png", "mime": "image/png"})]
assert "sticker" in names and "converter" in names, names

# the phone scanner: what it hands ZXing, and what it says when nothing is found
picture = os.path.join(tempfile.mkdtemp(), "p.png")
Image.new("RGB", (300, 200), "white").save(picture)
seen = []
def fake(data, w, h):
    seen.append(len(data) == w * h)
    return "hello" if len(seen) == 2 else None
assert qr_core.scan_android(picture, fake) == ("hello", "") and all(seen)
assert qr_core.scan_android(picture, lambda *a: None)[0] is None
assert qr_core.scan_android(picture + ".no", fake) == (None, "Could not read that picture.")

from screens import morse_screen
m = morse_screen.MorseScreen(name="m")
for mark in "...":
    m.mark(mark)
m._end_letter()
m.mark("-")
m._end_letter()
assert m.input.text == "... - " and m.output.text == "ST", (m.input.text, m.output.text)
m._end_word(); m._gap(" / "); assert m.input.text == "... - / "
m.input.text = ""
m.toggle_mode()
m.key_down(); m.key_up()
m.key_down(); m._down -= 1; m.key_up()
assert m.input.text == ".-", m.input.text
m.on_leave()

from screens.sticker_screen import StickerScreen, GREEN, OTHER, NONE
s = StickerScreen(name="s")
assert s.tune.height == 0
s.back_sp.text = GREEN
assert s.tune.height > 0 and s.colour_in.parent is None
s.back_sp.text = OTHER
assert s.colour_in.parent is s.tune
s.nudge(1000); assert s.strength.value == s.strength.max
s.back_sp.text = NONE
assert s.tune.height == 0

from screens.file_converter_screen import FileConverterScreen
c = FileConverterScreen(name="c"); c.add_path(picture)
assert c._files == [picture] and c.tab == "convert"
print("dec 20 fixes OK")
