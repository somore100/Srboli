# tests/test_picture_text.py - xvfb-run -a python3 tests/test_picture_text.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, shutil, subprocess, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import ocr_core as o

tmp = tempfile.mkdtemp()
pic = os.path.join(tmp, "a b.png")
from PIL import Image
Image.new("RGB", (40, 20), "white").save(pic)
assert o.tidy(" x \n\n\n y\n\n\f") == " x\n\n y"
for bad, words in ((pic + "x", "does not exist"), (__file__, "not a picture")):
    try:
        o.read_file(bad)
        raise SystemExit("accepted " + bad)
    except o.OcrError as e:
        assert words in str(e), e
try:
    o.read_file(pic, which=lambda n: None)
    raise SystemExit("read without tesseract")
except o.OcrError as e:
    assert "install tesseract" in str(e)
calls = []
def run(argv, **kw):
    calls.append(argv)
    return subprocess.CompletedProcess(argv, 0, b"Hello \nworld\n\f", b"")
assert o.read_file(pic, "slv", which=lambda n: "/usr/bin/tesseract", run=run) == "Hello\nworld"
assert calls == [["/usr/bin/tesseract", pic, "stdout", "-l", "slv"]]

from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from screens.picture_text_screen import PictureTextScreen

sc = PictureTextScreen(name="picture_text")
Window.add_widget(sc)

def load(found=None, error=None):
    def fake(path, *a, **k):
        if error:
            raise o.OcrError(error)
        return found
    o.read_file = fake
    sc.load(pic)
    sc.worker.join(5)
    for _ in range(5):
        EventLoop.idle()

load("two words\nand more")
assert sc.text.text == "two words\nand more" and "4 words on 2 lines" in sc.status.text, sc.status.text
assert sc.picture.height > 0 and not sc.busy
load("")
assert "No text" in sc.status.text
load(error="broken")
assert sc.status.text == "broken" and not sc.busy
sc._home = lambda: tmp
sc.save()
saved = [f for f in os.listdir(tmp) if f.startswith("Picture text")]
assert len(saved) == 1 and open(os.path.join(tmp, saved[0])).read() == "two words\nand more"
sc.clear()
assert not sc.text.text and sc.picture.height == 0
print("picture text OK")
