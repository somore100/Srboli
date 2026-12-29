# tests/test_sticker.py - Sticker & GIF Maker: xvfb-run -a python3 tests/test_sticker.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageDraw
from core import sticker_core as s

r = tempfile.mkdtemp()


def picture(bg, x=20):
    im = Image.new("RGB", (100, 80), bg)
    ImageDraw.Draw(im).rectangle((x, 20, x + 40, 60), fill=(200, 30, 30))
    return im


def alpha(img, xy):
    return img.getpixel(xy)[3]


# each way of taking the background away
for bg, mode, colour in (((0, 200, 40), "green", None), ((0, 0, 0), "colour", (0, 0, 0)),
                         ((255, 255, 255), "colour", (255, 255, 255))):
    cut = s.cut_out([picture(bg).convert("RGBA")], mode, colour or (0, 0, 0), 80)[0]
    assert (alpha(cut, (3, 3)), alpha(cut, (40, 40))) == (0, 255), (mode, colour)
    assert cut.getpixel((40, 40))[:3] == (200, 30, 30)

# a moving GIF keeps its frames and timing; transparency survives writing
src = os.path.join(r, "move.gif")
frames = [picture((0, 200, 40), x) for x in (5, 25, 45)]
frames[0].save(src, save_all=True, append_images=frames[1:], duration=[100, 200, 300], loop=0)
got, times = s.load_frames(src)
assert len(got) == 3 and times == [100, 200, 300], times
cut = s.cut_out(got, "green")
out, about = s.save(cut, times, os.path.join(r, "out"), "move", "gif")
with Image.open(out) as im:
    assert im.n_frames == 3
    im.seek(2)
    last = im.convert("RGBA")
    assert alpha(last, (3, 3)) == 0 and alpha(last, (65, 40)) == 255
    assert alpha(last, (10, 40)) == 0, "the earlier frame must not stay behind"
again, _ = s.save(cut, times, os.path.join(r, "out"), "move", "gif")
assert again != out                                              # nothing is overwritten

out, about = s.save(cut, times, os.path.join(r, "out"), "move", "sticker")
with Image.open(out) as im:
    assert im.size == (512, 512) and im.n_frames == 3, (im.size, about)
    assert alpha(im.convert("RGBA"), (2, 2)) == 0

# one still picture, both ways
one = os.path.join(r, "one.png")
picture((0, 200, 40)).save(one)
got, times = s.load_frames(one)
for kind, ext in (("gif", ".gif"), ("sticker", ".webp")):
    out, _ = s.save(s.cut_out(got, "green"), times, os.path.join(r, "out"), "one", kind)
    with Image.open(out) as im:
        assert out.endswith(ext) and alpha(im.convert("RGBA"), (2, 2)) == 0

# a video, cut to the asked length
if shutil.which("ffmpeg"):
    video = os.path.join(r, "v.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=3",
                    "-pix_fmt", "yuv420p", video], check=True)
    got, times = s.load_frames(video, start=1.0, length=1.0, fps=8)
    assert len(got) == 8 and times[0] == 125 and got[0].size == (320, 240), (len(got), got[0].size)
for bad in (os.path.join(r, "none.mp4"), __file__):
    try:
        s.load_frames(bad)
        raise AssertionError("accepted " + bad)
    except s.StickerError:
        pass

# the screen, from choosing to a saved file
from kivy.clock import Clock
from kivy.core.window import Window
from screens import sticker_screen as ui

scr = ui.StickerScreen(name="sticker")
Window.add_widget(scr)
scr.run()
assert "Choose" in scr.status.text
scr.use(src)
scr.back_sp.text = ui.GREEN


def finish():
    scr.worker.join(60)
    for _ in range(5):
        Clock.tick()


scr.run(preview=True); finish()
assert scr.out.endswith(".png") and "first frame" in scr.status.text, scr.status.text
scr.run(); finish()
assert scr.out.endswith(".gif") and os.path.isfile(scr.out) and "Saved" in scr.status.text, scr.status.text
scr.inputs["fps"].text = "x"
scr.run()
assert "numbers" in scr.status.text
print("sticker OK")
