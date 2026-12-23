# Videos without bundled codecs: reading ffprobe's answer, real frames from ffmpeg, the
# build check for GPL files, and ffplay being taken from a download only when it's there.
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "ci"))
from core import video_stream as vs                      # noqa: E402
from core import helpers_core                            # noqa: E402
import check_licences                                    # noqa: E402

info = vs.read_probe({"streams": [{"width": 1920, "height": 1080, "avg_frame_rate": "60/1"}],
                      "format": {"duration": "2.5"}})
assert info == {"width": 1280, "height": 720, "fps": 30, "duration": 2.5}, info
turned = vs.read_probe({"streams": [{"width": 640, "height": 360, "avg_frame_rate": "0/0",
                                     "side_data_list": [{"rotation": -90}]}]})
assert (turned["width"], turned["height"]) == (360, 640) and turned["fps"] == 25
try:
    vs.read_probe({"streams": []})
    raise AssertionError("no video stream")
except vs.VideoError:
    pass

tmp = tempfile.mkdtemp()
assert check_licences.found(tmp) == []
for name in ("libx264-abc.so.164", "libcv2.so", "libreadline.so.8"):
    open(os.path.join(tmp, name), "w").close()
assert sorted(p for p, _why in check_licences.found(tmp)) == ["libreadline.so.8", "libx264-abc.so.164"]
spec = open(os.path.join(ROOT, "srboli.spec"), encoding="utf-8").read()
wanted = open(os.path.join(ROOT, "requirements-desktop.txt"), encoding="utf-8").read()
assert "'ffpyplayer'," in spec and "\nffpyplayer" not in wanted

exe = helpers_core._exe
for inside in (("ffmpeg", "ffprobe"), ("ffmpeg", "ffprobe", "ffplay")):
    archive, out = os.path.join(tmp, "a.zip"), tempfile.mkdtemp()
    with zipfile.ZipFile(archive, "w") as z:
        for name in inside:
            z.writestr("x/bin/" + exe(name), "program")
    helpers_core.take_programs(archive, out, ("ffmpeg", "ffprobe"), extra=("ffplay",))
    assert sorted(os.listdir(out)) == sorted(map(exe, inside))

if vs.missing():
    print("video stream: OK (no ffmpeg here, frames not tried)")
    sys.exit(0)
clip = os.path.join(tmp, "c.mp4")
subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=64x48:rate=10",
                "-pix_fmt", "yuv420p", clip], check=True)
info = vs.probe(clip)
assert (info["width"], info["height"], info["fps"]) == (64, 48, 10) and abs(info["duration"] - 2) < 0.2
for start, count, expected in ((0, 0, 20), (1.0, 0, 10), (0.5, 1, 1)):
    stream, frames = vs.Stream(clip, info, start, count), 0
    while True:
        frame = stream.frames.get(timeout=20)
        if frame is None:
            break
        assert len(frame) == 64 * 48 * 3
        frames += 1
    assert abs(frames - expected) <= 1, (start, count, frames)
    stream.close()
stream = vs.Stream(clip, info)                           # closing early leaves nothing running
stream.close()
assert stream._video.poll() is not None
print("video stream: OK")
