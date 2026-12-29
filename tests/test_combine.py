# tests/test_combine.py - xvfb-run -a python3 tests/test_combine.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, shutil, subprocess, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image
from core import combine_core as c

tmp = tempfile.mkdtemp()
def put(name, data):
    p = os.path.join(tmp, name)
    with open(p, "wb") as f:
        f.write(data)
    return p
a, b = put("a.py", b"x = 1\r\n\r\n"), put("b.py", "\ufeffy = 2".encode())
u = put("u.txt", "\u010d".encode("utf-16"))
pic = os.path.join(tmp, "p.png"); Image.new("RGB", (80, 40), "red").save(pic)
assert c.plan([a, b]) == "text" and c.plan([pic, "v.MP4"]) == "picture"
for bad, words in (([], "Add some"), ([a, pic], "separately")):
    try:
        c.plan(bad); raise SystemExit("accepted")
    except c.CombineError as e:
        assert words in str(e)
assert c.join_text([a, b]) == "===== a.py =====\nx = 1\n\n===== b.py =====\ny = 2\n"
assert c.join_text([a, u], headers=False) == "x = 1\n\n\u010d\n"
try:
    c.join_text([put("z.dat", b"\x00\x01")]); raise SystemExit("accepted binary")
except c.CombineError as e:
    assert "not a text file" in str(e)
out = os.path.join(tmp, "out")
made, about = c.combine([a, b], out)
assert made.endswith("combined.py") and "2 files" in about, (made, about)
assert c.combine([a, u], out)[0].endswith("combined.txt")
made, about = c.combine([pic, pic], out, cols=2)
assert Image.open(made).width > 1000 and "2 pictures" in about
assert c.clock(5) == "0:05" and c.clock(3725) == "1:02:05"
if shutil.which("ffmpeg") and shutil.which("ffprobe"):
    video = os.path.join(tmp, "v.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=10",
                    video], check=True)
    frames = c.video_frames(video, 4)
    assert [round(t, 1) for _, t in frames] == [0.5, 1.5, 2.5, 3.5] and frames[0][0].size == (320, 240)
    made, about = c.combine([video, pic], out, frames=4)
    assert "5 pictures" in about, about
    shutil.copy(made, os.environ.get("COMBINE_SHOT", os.path.join(tmp, "shot.jpg")))
else:
    print("no ffmpeg: video frames not checked")
try:
    c.video_frames(a, 4, which=lambda n: None); raise SystemExit("no ffmpeg accepted")
except c.CombineError as e:
    assert "ffmpeg" in str(e)

from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from screens.combine_screen import CombineScreen
sc = CombineScreen(name="combine")
Window.add_widget(sc)
sc.add([b, a, a, os.path.join(tmp, "missing")])
assert sc.paths == [b, a]
sc.sort(); assert sc.paths == [a, b]
sc.move(0, 1); assert sc.paths == [b, a]
sc.move(0, -1); assert sc.paths == [b, a]
sc.remove(0); sc.add([b]); assert sc.paths == [a, b]
def go():
    sc.run()
    sc.worker.join(30)
    for _ in range(5):
        EventLoop.idle()
go()
assert sc.status.text.startswith("Saved (2 files") and not sc.busy, sc.status.text
assert os.path.isfile(sc.status.text.split("\n")[1])
sc.clear(); sc.add([pic]); go()
assert sc.preview.height > 0 and sc.preview.source.endswith(".jpg"), sc.status.text
sc.add([a]); sc.run()
assert "separately" in sc.status.text
print("combine OK")
