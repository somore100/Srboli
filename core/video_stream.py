# core/video_stream.py - video frames and sound from the computer's own ffmpeg. No Kivy.
#
# Srboli ships no video codecs: the usual Python player libraries bundle a GPL build of
# FFmpeg, which Srboli's licence cannot go with. ffmpeg (pictures) and ffplay (sound) are
# separate programs the computer has, or the user asks Srboli to download.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import atexit
import json
import os
import queue
import shutil
import subprocess
import threading
import weakref

MAX_W, MAX_H, MAX_FPS = 1280, 720, 30
# how sharp the picture is drawn: width, height, and whether decoding cuts corners
QUALITY = {"1080p": (1920, 1080, False), "720p": (1280, 720, False),
           "480p": (854, 480, False), "Fast": (854, 480, True)}
FPS_CHOICES = (60, 30, 24, 15)                  # "at most this many pictures a second"
SPEEDS = (0.25, 0.5, 1.0, 1.25, 1.5, 2.0)
_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_running = weakref.WeakSet()


class VideoError(Exception):
    pass


def missing():
    """"" when videos can be played, else what is needed."""
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return ""
    return ("Playing videos needs ffmpeg, a free program that is not part of Srboli. Get it "
            "in Settings (Helpers), or install it with your system.")


def has_sound():
    return bool(shutil.which("ffplay"))


def _rate(text):
    """The file's own frames a second."""
    try:
        top, _, bottom = str(text).partition("/")
        value = float(top) / float(bottom or 1)
    except (ValueError, ZeroDivisionError):
        value = 0
    return value if 0 < value <= 1000 else 25.0


def fit(width, height, max_w=MAX_W, max_h=MAX_H):
    """The size frames are asked for: within max_w x max_h, even, same shape."""
    scale = min(1.0, max_w / width, max_h / height)
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def shown_rate(source_fps, speed=1.0, max_fps=MAX_FPS):
    """Pictures a second to draw: what the file gives at this speed, up to the limit."""
    return min(float(max_fps), source_fps * speed)


def sized(info, quality):
    """`info` with the frame size of a quality."""
    max_w, max_h, fast = QUALITY[quality]
    width, height = fit(info["source_width"], info["source_height"], max_w, max_h)
    return dict(info, width=width, height=height, fast=fast)


def atempo(speed):
    """ffplay's filter for this speed (one step goes no lower than half)."""
    steps = []
    while speed < 0.5:
        steps.append(0.5)
        speed /= 0.5
    return ",".join(f"atempo={x:g}" for x in steps + [speed])


def read_probe(data):
    """ffprobe's answer -> {"width", "height", "fps", "duration"} of the frames to expect,
    and the file's own "source_width", "source_height", "source_fps"."""
    try:
        video = data["streams"][0]
        width, height = int(video["width"]), int(video["height"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise VideoError("There is no video in this file.") from None
    turned = (video.get("tags") or {}).get("rotate")
    for extra in video.get("side_data_list") or []:
        turned = extra.get("rotation", turned)
    try:
        if int(float(turned or 0)) % 180:          # ffmpeg turns it upright by itself
            width, height = height, width
    except ValueError:
        pass
    try:
        duration = float((data.get("format") or {}).get("duration") or 0)
    except ValueError:
        duration = 0.0
    rate = _rate(video.get("avg_frame_rate"))
    small_w, small_h = fit(width, height)
    return {"width": small_w, "height": small_h, "duration": duration,
            "fps": min(rate, MAX_FPS), "source_width": width, "source_height": height,
            "source_fps": rate}


def probe(path):
    if missing():
        raise VideoError(missing())
    try:
        out = subprocess.run(
            [shutil.which("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,avg_frame_rate:stream_tags=rotate:stream_side_data=rotation:"
             "format=duration", "-of", "json", "-i", os.path.abspath(path)],
            capture_output=True, timeout=30, creationflags=_NO_WINDOW)
        return read_probe(json.loads(out.stdout or b"{}"))
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        raise VideoError(f"This video could not be read: {e}") from None


class Stream:
    """Frames of `path` from `start` seconds on, a few ahead. frames holds the raw RGB
    bytes, then None at the end. info["fps"] frames make one second of watching at
    `speed`."""

    def __init__(self, path, info, start=0.0, count=0, speed=1.0):
        self.path, self.start = os.path.abspath(path), max(0.0, start)
        self.speed = speed
        self.size = info["width"] * info["height"] * 3
        self.frames = queue.Queue(maxsize=8)
        self.closed = False
        self._sound = None
        # frames that will be thrown away are dropped before the resizing, not after
        steps = [f"setpts=PTS/{speed:g}"] if speed != 1 else []
        steps += [f"fps={info['fps']:.3f}", f"scale={info['width']}:{info['height']}"]
        quick = ["-skip_loop_filter", "all", "-flags2", "fast"] if info.get("fast") else []
        command = [shutil.which("ffmpeg"), "-v", "error", "-nostdin", *quick,
                   "-ss", f"{self.start:.4f}", "-i", self.path, "-map", "0:v:0", "-an", "-sn",
                   "-vf", ",".join(steps), "-pix_fmt", "rgb24", "-f", "rawvideo"]
        if count:
            command += ["-frames:v", str(count)]
        self._video = subprocess.Popen(command + ["pipe:1"], stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                       creationflags=_NO_WINDOW)
        _running.add(self)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            while not self.closed:
                frame = self._video.stdout.read(self.size)
                if len(frame) < self.size:
                    break
                self._put(frame)
        except (OSError, ValueError):
            pass
        self._put(None)

    def _put(self, item):
        while not self.closed:
            try:
                return self.frames.put(item, timeout=0.1)
            except queue.Full:
                pass

    def play_sound(self):
        """Sound from the same place, if ffplay is there. A video without any is fine."""
        ffplay = shutil.which("ffplay")
        if ffplay and not self.closed and self._sound is None:
            try:
                pace = ["-af", atempo(self.speed)] if self.speed != 1 else []
                self._sound = subprocess.Popen(
                    [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-vn", "-sn",
                     *pace, "-ss", f"{self.start:.3f}", "-i", self.path],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW)
            except OSError:
                pass

    def close(self):
        self.closed = True
        for process in (self._video, self._sound):
            if process is not None and process.poll() is None:
                process.kill()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
        if self._video.stdout:
            try:
                self._video.stdout.close()
            except (OSError, ValueError):
                pass


@atexit.register
def _stop_all():
    for stream in list(_running):
        stream.close()
