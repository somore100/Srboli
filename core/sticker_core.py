# core/sticker_core.py - make a GIF or a sticker from a video or a picture, and
# take its background away: a chosen colour (green screen, black...) with Pillow
# alone, or AI through the optional "rembg" package. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib.util
import os
import shutil
import subprocess
import tempfile

from PIL import Image, ImageChops, ImageOps, ImageSequence, features

VIDEOS = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".3gp", ".flv", ".wmv", ".mpg", ".mpeg"}
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
MAX_SECONDS = 15.0
MAX_FRAMES = 120
GIF_SIDE = 480
STICKER_SIDE = 512          # what chat apps expect of a sticker
STICKER_BYTES = 500_000     # their limit for a moving one


class StickerError(Exception):
    pass


def on_android():
    return "ANDROID_ARGUMENT" in os.environ


def is_video(path):
    return os.path.splitext(path)[1].lower() in VIDEOS


def ai_available():
    return importlib.util.find_spec("rembg") is not None


# ── reading ──────────────────────────────────────────────────────────────────
def _fit(img, side):
    img = img.convert("RGBA")
    if max(img.size) > side:
        img.thumbnail((side, side), Image.LANCZOS)
    return img


def _video_frames(path, start, length, fps, side, progress=None):
    count = max(1, min(MAX_FRAMES, int(round(length * fps))))
    frames = []
    with tempfile.TemporaryDirectory(prefix="srboli-sticker-") as tmp:
        if on_android():
            from core import android_media
            meta = android_media.video_meta(path)
            total = meta[0] if meta else 0
            if total <= 0:
                raise StickerError("Android could not read that video.")
            for n in range(count):
                at = start + n / fps
                if at >= total:
                    break
                out = os.path.join(tmp, f"{n:04d}.jpg")
                if android_media.video_frame_jpeg(path, out, at / total, 90, exact=True):
                    with Image.open(out) as im:
                        frames.append(_fit(im, side))
                if progress:
                    progress(n + 1, count)
        else:
            ffmpeg = shutil.which("ffmpeg")
            if not ffmpeg:
                raise StickerError("Reading a video needs ffmpeg (Settings > Helper programs), or use a picture or GIF.")
            done = subprocess.run(
                [ffmpeg, "-v", "error", "-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", path,
                 "-vf", f"fps={fps},scale='min({side},iw)':-2", "-frames:v", str(count),
                 os.path.join(tmp, "%04d.png")], capture_output=True, timeout=300)
            if done.returncode != 0:
                raise StickerError("That video could not be read.")
            for name in sorted(os.listdir(tmp)):
                with Image.open(os.path.join(tmp, name)) as im:
                    frames.append(_fit(im, side))
    if not frames:
        raise StickerError("Nothing there: is the start time past the end of the video?")
    return frames, [int(round(1000 / fps))] * len(frames)


def load_frames(path, start=0.0, length=3.0, fps=10, side=GIF_SIDE, progress=None):
    """([RGBA frames], [milliseconds each]). `start` and `length` cut videos;
    a moving GIF or WebP keeps its own timing."""
    if not os.path.isfile(path):
        raise StickerError("Choose a video or a picture first.")
    start = max(0.0, float(start))
    length = max(0.1, min(MAX_SECONDS, float(length)))
    fps = max(1, min(30, int(fps)))
    if is_video(path):
        return _video_frames(path, start, length, fps, side, progress)
    if os.path.splitext(path)[1].lower() not in PICTURES:
        raise StickerError("That is neither a video nor a picture.")
    frames, times = [], []
    try:
        with Image.open(path) as im:
            moving = getattr(im, "n_frames", 1) > 1
            for frame in ImageSequence.Iterator(im):
                frames.append(_fit(frame if moving else ImageOps.exif_transpose(frame), side))
                times.append(int(frame.info.get("duration", 100)) or 100)
                if len(frames) >= MAX_FRAMES:
                    break
    except OSError:
        raise StickerError("That picture could not be read.")
    return frames, times


# ── the background ───────────────────────────────────────────────────────────
def remove_colour(img, rgb, tolerance=80):
    """Make everything close to `rgb` see-through, with a soft edge.
    tolerance 0..255: how far a colour may be and still count as background."""
    img = img.convert("RGBA")
    diff = ImageChops.difference(img.convert("RGB"), Image.new("RGB", img.size, tuple(rgb)))
    r, g, b = diff.split()
    far = ImageChops.lighter(ImageChops.lighter(r, g), b)       # the channel furthest off
    tolerance = max(0, min(255, int(tolerance)))
    edge = max(8, tolerance // 3)
    mask = far.point([0 if v <= tolerance else min(255, (v - tolerance) * 255 // edge)
                      for v in range(256)])
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    return img


def green_key(img, tolerance=80):
    """A green screen is judged by how much greener than red and blue a pixel
    is, so shadows and creases on the screen go too."""
    img = img.convert("RGBA")
    r, g, b, a = img.split()
    lead = ImageChops.subtract(g, ImageChops.lighter(r, b))     # 0 when not greenish
    limit = max(5, 120 - int(tolerance))                        # more tolerance, less lead needed
    mask = lead.point([255 if v <= limit // 2 else max(0, (limit - v) * 255 // max(1, limit - limit // 2))
                       for v in range(256)])
    spill = ImageChops.darker(g, ImageChops.lighter(r, b))      # no green fringe
    g.paste(spill, mask=mask.point([255 if v < 255 else 0 for v in range(256)]))
    return Image.merge("RGBA", (r, g, b, ImageChops.multiply(a, mask)))


def ai_remover():
    try:
        from rembg import new_session, remove
    except Exception as e:
        raise StickerError(f"AI removal needs the rembg package: {e}")
    session = new_session()
    return lambda img: remove(img, session=session).convert("RGBA")


def cut_out(frames, mode="none", colour=(0, 0, 0), tolerance=80, progress=None):
    """mode: "none", "green", "colour" or "ai"."""
    if mode == "none":
        return frames
    if mode == "green":
        fn = lambda f: green_key(f, tolerance)
    elif mode == "colour":
        fn = lambda f: remove_colour(f, colour, tolerance)
    else:
        fn = ai_remover()
    out = []
    for n, frame in enumerate(frames):
        out.append(fn(frame))
        if progress:
            progress(n + 1, len(frames))
    return out


# ── writing ──────────────────────────────────────────────────────────────────
def _gif_frame(img):
    """255 colours plus one see-through index (GIF has no half see-through)."""
    pal = img.convert("RGB").quantize(colors=255)
    colours = (pal.getpalette() or [])[:765]
    pal.putpalette(colours + [0] * (768 - len(colours)))
    pal.paste(255, mask=img.getchannel("A").point([255 if v < 128 else 0 for v in range(256)]))
    pal.info["transparency"] = 255
    return pal


def _square(img, side=STICKER_SIDE):
    """Centred on a see-through square, as large as it fits."""
    scale = side / max(img.size)
    img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    return canvas


def _free(path):
    stem, ext = os.path.splitext(path)
    n, out = 2, path
    while os.path.exists(out):
        out, n = f"{stem} {n}{ext}", n + 1
    return out


def save(frames, times, out_dir, name, kind="gif"):
    """kind "gif" or "sticker" (512x512 WebP, moving if there are several
    frames). Returns (path, what to tell the user)."""
    if kind != "gif" and not features.check("webp"):
        raise StickerError("This copy of Srboli cannot write WebP stickers. Choose GIF.")
    os.makedirs(out_dir, exist_ok=True)
    path = _free(os.path.join(out_dir, name + (".gif" if kind == "gif" else ".webp")))
    timing = times if len(frames) > 1 else times[0]     # one frame takes one number, not a list
    if kind == "gif":
        ready = [_gif_frame(f) for f in frames]
        ready[0].save(path, save_all=len(ready) > 1, append_images=ready[1:], duration=timing,
                      loop=0, disposal=2, transparency=255, optimize=False)
    else:
        square = [_square(f) for f in frames]
        for quality in (80, 60, 40, 20):        # until it is under the chat apps' limit
            square[0].save(path, "WEBP", save_all=len(square) > 1, append_images=square[1:],
                           duration=timing, loop=0, quality=quality)
            if os.path.getsize(path) <= STICKER_BYTES:
                break
    size = os.path.getsize(path)
    about = f"{len(frames)} frame(s), {size / 1000:.0f} KB"
    if kind == "sticker" and size > STICKER_BYTES:
        about += " - over the 500 KB many chat apps allow: make it shorter or fewer frames a second"
    return path, about
