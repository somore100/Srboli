# core/video_stream.py - video frames and sound from the computer's own ffmpeg. No Kivy.
#
# Srboli ships no video codecs: the usual Python player libraries bundle a GPL build of
# FFmpeg, which Srboli's licence cannot go with. ffmpeg (pictures) and ffplay (sound) are
# separate programs the computer has, or the user asks Srboli to download.
import atexit
import json
import os
import queue
import shutil
import subprocess
import threading
import weakref

MAX_W, MAX_H, MAX_FPS = 1280, 720, 30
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
    try:
        top, _, bottom = str(text).partition("/")
        value = float(top) / float(bottom or 1)
    except (ValueError, ZeroDivisionError):
        value = 0
    return min(value, MAX_FPS) if value > 0 else 25.0


def fit(width, height):
    """The size frames are asked for: within 1280x720, even, same shape."""
    scale = min(1.0, MAX_W / width, MAX_H / height)
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


def read_probe(data):
    """ffprobe's answer -> {"width", "height", "fps", "duration"} of the frames to expect."""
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
    width, height = fit(width, height)
    return {"width": width, "height": height, "duration": duration,
            "fps": _rate(video.get("avg_frame_rate"))}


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
    bytes, then None at the end."""

    def __init__(self, path, info, start=0.0, count=0):
        self.path, self.start = os.path.abspath(path), max(0.0, start)
        self.size = info["width"] * info["height"] * 3
        self.frames = queue.Queue(maxsize=8)
        self.closed = False
        self._sound = None
        command = [shutil.which("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{self.start:.3f}",
                   "-i", self.path, "-map", "0:v:0", "-an", "-sn", "-vf",
                   f"scale={info['width']}:{info['height']},fps={info['fps']:.3f}",
                   "-pix_fmt", "rgb24", "-f", "rawvideo"]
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
                self._sound = subprocess.Popen(
                    [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-vn", "-sn",
                     "-ss", f"{self.start:.3f}", "-i", self.path],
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
