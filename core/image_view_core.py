# core/image_view_core.py - what the Image Viewer shows: which files are pictures and
# which come before and after one. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import re

from core import svg_core

IMAGE_EXT = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff", "ico"}
MAX_SIDE = 4096             # a bigger picture is shrunk for the screen: phones' limit
SHARED_COPIES = os.path.join("cache", "open_with")


def is_image(path):
    return os.path.splitext(path or "")[1].lower().lstrip(".") in IMAGE_EXT


def is_viewable(path):
    """What the viewers open: pictures, and SVG drawings (which nothing else here edits)."""
    return is_image(path) or svg_core.is_svg(path)


def natural(name):
    """Sorts photo2 before photo10."""
    return [(int(p), "") if p.isdigit() else (-1, p)
            for p in re.split(r"(\d+)", name.lower()) if p]


def siblings(path):
    """The pictures in the same folder, `path` among them. Only itself for a copy
    another app handed over: what lies beside it there is other shared files."""
    folder = os.path.dirname(os.path.abspath(path))
    if folder.endswith(SHARED_COPIES):
        return [path]
    try:
        names = [n for n in os.listdir(folder) if is_viewable(n) and not n.startswith(".")]
    except OSError:
        return [path]
    out = [os.path.join(folder, n) for n in sorted(names, key=natural)]
    here = os.path.abspath(path)
    return out if here in out else [path]
