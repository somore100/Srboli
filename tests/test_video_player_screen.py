# tests/test_video_player_screen.py - plays real (tiny) videos through the screen.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, time, shutil, subprocess, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
from kivy.core.window import Window
from core import theme
from screens.video_player_screen import VideoPlayerScreen

if not shutil.which("ffmpeg"):
    print("video player screen SKIPPED (no ffmpeg to make test videos)")
    raise SystemExit(0)
d = tempfile.mkdtemp()
for name, secs in (("one.mp4", 1), ("two.mp4", 6)):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    f"testsrc=duration={secs}:size=320x180:rate=15", "-pix_fmt", "yuv420p",
                    os.path.join(d, name)], check=True)

theme.install()
EventLoop.ensure_window()
Window.size = (420, 820)
sc = VideoPlayerScreen(name="video"); Window.add_widget(sc)

def run(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        EventLoop.idle()
        time.sleep(0.01)
    return until()

assert sc.add([d]) == 2 and len(sc.list_box.children) == 2
sc.open(0)
assert run(8, lambda: sc.video is not None and sc.video.duration > 0)
assert run(8, lambda: sc.queue.index == 1), "the next video did not start by itself"
assert run(8, lambda: sc.video is not None and sc.video.position > 0.5 and sc.dur_label.text == "0:06")
assert 0 < sc.seek.value < 1
run(0.3)
assert sc.picture.height > sc.height * 0.4 and sc.sv.height == 0, (sc.picture.height, sc.height)
sc.toggle_list(); run(0.3)
assert sc.sv.height > 0 and not sc.sv.disabled
sc.toggle_list()
order = list(sc.body.children)
sc.full_screen(True); run(0.5)
assert sc.full_btn.text == "Exit full" and sc.picture.height > Window.height * 0.7
Window.dispatch("on_key_down", 32, 0, None, [])
assert sc.video.state == "pause"
Window.dispatch("on_key_down", 32, 0, None, [])
Window.dispatch("on_key_down", 27, 0, None, [])
run(0.3)
assert sc._full is None and list(sc.body.children) == order
sc.toggle(); assert sc.video.state == "pause" and sc.play_btn.text == "Play"
sc.toggle(); assert sc.video.state == "play"
before = sc.video.position
sc.jump(3)
assert run(5, lambda: sc.video.position > before + 2), (before, sc.video.position)
if len(sys.argv) > 1:
    run(0.5)
    Window.screenshot(name=sys.argv[1])
# speed, frame limit, sharpness and frame by frame
sc.speed_pick.text = "Speed 2x"
sc.fps_pick.text = "15 FPS max"
sc.quality_pick.text = "Fast"
assert sc.choices() == {"speed": 2.0, "max_fps": 15, "quality": "Fast"}
assert sc.video.speed == 2.0 and sc.video.info["fps"] == 15 and sc.video.state == "play"
sc.video.seek(0.0)
before = sc.video.position
run(2.6)                                                  # ends at 3 s: 6 s of video
assert sc.video.position - before > 3.5, (before, sc.video.position)      # twice as fast
assert sc.video.live_fps > 8 and "drawing" in sc.stats.text, sc.stats.text
sc.speed_pick.text = "Speed 0.5x"
sc.video.seek(0.3)
sc.frame_step(1)
assert sc.video.state == "pause" and sc.play_btn.text == "Play"
assert run(5, lambda: sc.video._wanted is None)
at = sc.video.frame
for by in (1, 1, 1, -1):
    sc.frame_step(by)
    assert run(5, lambda: sc.video._wanted is None)
assert sc.video.frame == at + 2 and abs(sc.video.position - (at + 2) / 15) < 0.01
run(0.4)
assert f"frame {at + 3}" in sc.stats.text, sc.stats.text
sc.faster(1)
assert sc.speed_pick.text == "Speed 1x" and sc.video.speed == 1.0
sc.toggle()
assert sc.video.state == "play"
sc.rename("renamed")
assert os.path.isfile(os.path.join(d, "renamed.mp4")) and sc.video is None
sc.step(-1)
assert sc.queue.index == 0 and sc.video is not None
sc.on_leave()
assert sc.video is None
# one video off the list: the file stays, and the chosen one stays chosen
files = list(sc.queue.items)
sc.queue.select(1)
sc.remove(0)
assert sc.queue.items == files[1:] and sc.queue.current == files[1]
assert os.path.isfile(files[0]) and len(sc.list_box.children) == len(files) - 1
print("video player screen OK")
