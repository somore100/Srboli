# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Files that go with a report. Pictures are shrunk so a phone photo does not weigh 8 MB."""
import base64
import io
import mimetypes
import os

MAX_FILES = 4
MAX_TOTAL = 5 * 1024 * 1024
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".heic")


def _shrunk(path):
    """(name, bytes) of a picture as a JPEG of at most 1600 pixels, or None."""
    try:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")     # also drops the photo's location data
            im.thumbnail((1600, 1600))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=82)
        return os.path.splitext(os.path.basename(path))[0] + ".jpg", out.getvalue()
    except Exception:
        return None


def pack(paths):
    """[{"name", "type", "data" (base64)}] - ValueError, worded for the user, when it cannot."""
    if len(paths) > MAX_FILES:
        raise ValueError(f"At most {MAX_FILES} files.")
    out, total = [], 0
    for path in paths:
        small = _shrunk(path) if path.lower().endswith(PICTURES) and not path.lower().endswith(".gif") else None
        try:
            if small:
                name, data = small
            else:
                if os.path.getsize(path) > MAX_TOTAL:
                    raise ValueError(f"{os.path.basename(path)} is too big.")
                with open(path, "rb") as fh:
                    name, data = os.path.basename(path), fh.read()
        except OSError as e:
            raise ValueError(f"Could not read {os.path.basename(path)}: {e}")
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError("The files are too big together (5 MB at most).")
        out.append({"name": name, "type": mimetypes.guess_type(name)[0] or "application/octet-stream",
                    "data": base64.b64encode(data).decode("ascii")})
    return out
