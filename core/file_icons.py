# core/file_icons.py - icons and thumbnails for the file pickers. Kivy-free.
#   category(path)            -> "image" | "video" | "audio" | ... | "folder"
#   icon_png(category, side)  -> PNG bytes of a drawn icon (no image files needed)
#   Thumbs                    -> makes small pictures of images (and videos when it can) on
#                                two worker threads, newest request last, with a cache
# Never raises: a file that can't be read just keeps its type icon.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io
import os
import shutil
import subprocess
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

EXTS = {
    "image": {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico", ".heic", ".svg"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv", ".3gp", ".mpg", ".mpeg", ".ts"},
    "audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".wma", ".mid"},
    "document": {".pdf", ".doc", ".docx", ".odt", ".rtf", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".epub"},
    "text": {".txt", ".md", ".log", ".csv", ".json", ".xml", ".ini", ".cfg", ".yaml", ".yml", ".toml"},
    "code": {".py", ".js", ".ts", ".java", ".c", ".h", ".cpp", ".cs", ".go", ".rs", ".html", ".css", ".sh", ".bat",
             ".lua", ".kt", ".php", ".rb", ".sql"},
    "archive": {".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".iso", ".img"},
    "program": {".exe", ".apk", ".msi", ".deb", ".rpm", ".appimage", ".dll", ".so"},
}
COLORS = {  # the colour of each kind's page
    "image": (66, 153, 225), "video": (229, 80, 80), "audio": (56, 178, 122),
    "document": (90, 120, 220), "text": (150, 160, 175), "code": (160, 110, 220),
    "archive": (235, 160, 50), "program": (110, 120, 130), "other": (150, 155, 165),
    "folder": (77, 148, 235),
}
THUMB_KINDS = ("image", "video")


def category(path, isdir=False):
    if isdir:
        return "folder"
    ext = os.path.splitext(path)[1].lower()
    for kind, exts in EXTS.items():
        if ext in exts:
            return kind
    return "other"


def icon_png(kind, side=128):
    """A drawn icon: a folder, or a page whose colour and symbol say what is inside."""
    from PIL import Image, ImageDraw
    k = 4
    s = side * k
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r, g, b = COLORS.get(kind, COLORS["other"])
    col, dark = (r, g, b, 255), (max(r - 45, 0), max(g - 45, 0), max(b - 45, 0), 255)
    white = (255, 255, 255, 235)
    u = s / 100.0
    if kind == "folder":
        d.rounded_rectangle([8 * u, 24 * u, 92 * u, 84 * u], 7 * u, fill=dark)
        d.rounded_rectangle([8 * u, 18 * u, 44 * u, 36 * u], 6 * u, fill=dark)
        d.rounded_rectangle([8 * u, 32 * u, 92 * u, 84 * u], 7 * u, fill=col)
    else:
        d.rounded_rectangle([20 * u, 8 * u, 80 * u, 92 * u], 7 * u, fill=col)
        d.polygon([(62 * u, 8 * u), (80 * u, 26 * u), (62 * u, 26 * u)], fill=dark)
        cx, cy = 50 * u, 56 * u
        if kind == "video":
            d.polygon([(40 * u, 42 * u), (40 * u, 70 * u), (64 * u, 56 * u)], fill=white)
        elif kind == "audio":
            d.ellipse([36 * u, 58 * u, 50 * u, 70 * u], fill=white)
            d.rectangle([47 * u, 38 * u, 51 * u, 64 * u], fill=white)
            d.polygon([(51 * u, 38 * u), (64 * u, 44 * u), (51 * u, 49 * u)], fill=white)
        elif kind == "image":
            d.ellipse([54 * u, 38 * u, 64 * u, 48 * u], fill=white)
            d.polygon([(32 * u, 74 * u), (46 * u, 52 * u), (56 * u, 66 * u), (62 * u, 58 * u), (70 * u, 74 * u)],
                      fill=white)
        elif kind in ("text", "document"):
            for i, w in enumerate((30, 30, 30, 18)):
                y = (40 + i * 10) * u
                d.rounded_rectangle([34 * u, y, (34 + w) * u, y + 4 * u], 2 * u, fill=white)
        elif kind == "code":
            d.line([(44 * u, 44 * u), (34 * u, 56 * u), (44 * u, 68 * u)], fill=white, width=int(4 * u))
            d.line([(56 * u, 44 * u), (66 * u, 56 * u), (56 * u, 68 * u)], fill=white, width=int(4 * u))
        elif kind == "archive":
            for i in range(5):
                y = (36 + i * 9) * u
                d.rectangle([47 * u, y, 53 * u, y + 5 * u], fill=white if i % 2 == 0 else dark)
            d.rounded_rectangle([44 * u, 78 * u, 56 * u, 88 * u], 3 * u, outline=white, width=int(2 * u))
        elif kind == "program":
            d.rounded_rectangle([34 * u, 42 * u, 66 * u, 72 * u], 4 * u, outline=white, width=int(3 * u))
            d.line([(34 * u, 50 * u), (66 * u, 50 * u)], fill=white, width=int(3 * u))
    out = io.BytesIO()
    im.resize((side, side), Image.LANCZOS).save(out, "PNG")
    return out.getvalue()


def video_frame_png(path, side=160):
    """One frame of a video as PNG bytes (ffmpeg on a computer, Android's own
    retriever on a phone), or None."""
    if "ANDROID_ARGUMENT" in os.environ:
        try:
            from jnius import autoclass
            retriever = autoclass("android.media.MediaMetadataRetriever")()
            retriever.setDataSource(path)
            bmp = retriever.getFrameAtTime(1000000)
            retriever.release()
            if bmp is None:
                return None
            fmt = autoclass("android.graphics.Bitmap$CompressFormat").PNG
            sink = autoclass("java.io.ByteArrayOutputStream")()
            bmp.compress(fmt, 90, sink)
            return bytes(sink.toByteArray())
        except Exception:
            return None
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    for at in ("1", "0"):
        try:
            p = subprocess.run([ff, "-v", "quiet", "-ss", at, "-i", path, "-frames:v", "1",
                                "-vf", f"scale={side}:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                               capture_output=True, timeout=8, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            return None
        if p.stdout[:4] == b"\x89PNG":
            return p.stdout
    return None


def can_thumb(kind):
    if kind == "image":
        return True
    return kind == "video" and ("ANDROID_ARGUMENT" in os.environ or bool(shutil.which("ffmpeg")))


def thumb_png(path, kind, side=160):
    if kind == "image":
        from core import preview_core
        return preview_core.thumbnail_png(path, side)
    if kind == "video":
        return video_frame_png(path, side)
    return None


class Thumbs:
    """Makes thumbnails in the background. request(path, kind, done, alive): `done(png)`
    is called from a worker thread; `alive()` is asked first, so a folder that has
    been left behind costs nothing."""

    def __init__(self, workers=2, keep=400):
        self._pool = ThreadPoolExecutor(max_workers=workers)
        self._cache = OrderedDict()
        self._lock = threading.Lock()
        self._keep = keep

    def request(self, path, kind, side, done, alive=lambda: True):
        try:
            key = (path, os.stat(path).st_mtime_ns, side)
        except OSError:
            return
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                png = self._cache[key]
            else:
                png = None
        if png is not None:
            done(png)
            return

        def work():
            if not alive():
                return
            made = thumb_png(path, kind, side)
            with self._lock:
                self._cache[key] = made
                while len(self._cache) > self._keep:
                    self._cache.popitem(last=False)
            if made and alive():
                done(made)
        self._pool.submit(work)
