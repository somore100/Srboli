# core/combine_core.py - many files into one: text files into one text, pictures and
# frames from videos into one picture. Kivy-free.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont

from core import image_tools_core as images

VIDEO_TYPES = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".3gp", ".ts", ".mpg", ".mpeg")
MAX_TEXT = 20 * 1024 * 1024
FRAME_WIDTH = 960


class CombineError(Exception):
    pass


def on_android():
    return "ANDROID_ARGUMENT" in os.environ


def kind_of(path):
    """"image", "video" or "text" (anything else is tried as text)."""
    if images.is_image(path):
        return "image"
    return "video" if path.lower().endswith(VIDEO_TYPES) else "text"


def plan(paths):
    """"text" or "picture" for this list, or CombineError saying why it cannot be."""
    if len(paths) < 1:
        raise CombineError("Add some files first.")
    kinds = {kind_of(p) for p in paths}
    if "text" in kinds:
        if len(kinds) > 1:
            raise CombineError("Text files cannot go into one file with pictures or videos. "
                               "Combine them separately.")
        return "text"
    return "picture"


def clock(seconds):
    s = int(seconds)
    h, m = divmod(s // 60, 60)
    return f"{h}:{m:02d}:{s % 60:02d}" if h else f"{m}:{s % 60:02d}"


def join_text(paths, headers=True):
    """All the files one after another, each under its name."""
    parts, total = [], 0
    for p in paths:
        name = os.path.basename(p)
        try:
            total += os.path.getsize(p)
            if total > MAX_TEXT:
                raise CombineError("Together these are over 20 MB of text. Add fewer files.")
            with open(p, "rb") as f:
                data = f.read()
        except OSError as e:
            raise CombineError(f"Could not read {name}: {e}")
        if b"\x00" in data[:4000] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise CombineError(f"{name} is not a text file.")
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        body = data.decode(encoding, "replace").replace("\r\n", "\n").rstrip("\n")
        parts.append(f"===== {name} =====\n{body}" if headers else body)
    return "\n\n".join(parts) + "\n"


def _duration(path, which, run):
    done = run([which("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", path],
               capture_output=True, text=True, timeout=60)
    return float(done.stdout.strip())


def video_frames(path, count, which=shutil.which, run=subprocess.run):
    """[(picture, seconds)] spread evenly over the video. A phone uses the nearest key
    frame; a computer needs ffmpeg."""
    name = os.path.basename(path)
    path = os.path.abspath(path)
    with tempfile.TemporaryDirectory(prefix="srboli-frames-") as tmp:
        if on_android():
            from core import android_media
            meta = android_media.video_meta(path)
            length = meta[0] if meta else 0

            def grab(share, at, out):
                return android_media.video_frame_jpeg(path, out, share, 90)
        else:
            if not (which("ffmpeg") and which("ffprobe")):
                raise CombineError("Taking frames from a video needs ffmpeg (Settings > Helper programs), or "
                                   "remove the videos from the list.")
            try:
                length = _duration(path, which, run)
            except (OSError, ValueError, subprocess.SubprocessError):
                raise CombineError(f"{name} does not look like a video.")

            def grab(share, at, out):
                done = run([which("ffmpeg"), "-v", "error", "-ss", f"{at:.3f}", "-i", path,
                            "-frames:v", "1", "-y", out], capture_output=True, timeout=120)
                return done.returncode == 0
        found = []
        for n in range(count):
            share = (n + 0.5) / count
            out = os.path.join(tmp, f"{n}.jpg")
            try:
                ok = grab(share, share * length, out)
            except (OSError, subprocess.SubprocessError):
                ok = False
            if ok and os.path.isfile(out):
                found.append((images.fit_max_side(images.load(out), FRAME_WIDTH).convert("RGB"),
                              share * length))
    if not found:
        raise CombineError(f"No picture could be taken from {name}.")
    return found


def stamp(picture, text):
    """`text` in the lower left corner, white on black."""
    picture = picture.convert("RGB")
    size = max(12, picture.width // 24)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:                       # an older Pillow has one size only
        font = ImageFont.load_default()
    draw = ImageDraw.Draw(picture)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
    x, y = 6, picture.height - (bottom - top) - 14
    draw.rectangle((x, y, x + right - left + 10, y + bottom - top + 10), fill=(0, 0, 0))
    draw.text((x + 5 - left, y + 5 - top), text, font=font, fill=(255, 255, 255))
    return picture


def combine(paths, out_dir, layout="grid", cols=3, frames=9, headers=True, progress=None,
            which=shutil.which, run=subprocess.run):
    """Make the one file. Returns (its path, a sentence about it)."""
    if plan(paths) == "text":
        text = join_text(paths, headers)
        extensions = {os.path.splitext(p)[1].lower() for p in paths}
        ext = extensions.pop() if len(extensions) == 1 else ""
        out = images.unique_path(out_dir, "combined", ext or ".txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        return out, f"{len(paths)} files, {text.count(chr(10))} lines"
    pictures = []
    for i, p in enumerate(paths, 1):
        if progress:
            progress(i, len(paths))
        if kind_of(p) == "video":
            label = os.path.splitext(os.path.basename(p))[0][:24]
            pictures += [stamp(img, f"{label}  {clock(at)}")
                         for img, at in video_frames(p, frames, which, run)]
        else:
            try:
                pictures.append(images.fit_max_side(images.load(p), 2400))
            except Exception as e:
                raise CombineError(f"Could not open {os.path.basename(p)}: {e}")
    width = {"grid": 1800, "vertical": 1200, "horizontal": 900}[layout]
    try:
        result = images.combine(pictures, layout, cols, gap=6, bg=(20, 20, 24), size=width)
    except ValueError as e:
        raise CombineError(str(e))
    out = images.unique_path(out_dir, "combined", ".jpg")
    images.save_image(result, out, "JPEG", 88)
    return out, f"{len(pictures)} pictures, {result.width} x {result.height} px"
