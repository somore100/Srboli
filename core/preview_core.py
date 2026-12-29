# core/preview_core.py - what the file pickers show about the highlighted file:
# a picture's thumbnail, a text file's first lines, or the kind and size.
# Kivy-free, so it can be tested. Never raises: a file it can't read says so.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import os

TEXT_BYTES = 4096
TEXT_LINES = 8
LINE_CHARS = 90
FOLDER_LIMIT = 1000           # count at most this many entries of a folder
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff", ".ico"}
KINDS = {
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v", ".wmv", ".flv"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus"},
    "PDF document": {".pdf"},
    "Archive": {".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2"},
    "Program": {".exe", ".apk", ".msi", ".deb", ".rpm", ".appimage", ".sh", ".bat"},
}


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def _text_lines(path):
    """The first lines if the file reads as text, else None."""
    try:
        with open(path, "rb") as f:
            head = f.read(TEXT_BYTES)
    except OSError:
        return None
    if b"\0" in head:
        return None
    for enc in ("utf-8", "utf-16") if head[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8",):
        try:
            text = head.decode(enc, errors="strict" if len(head) < TEXT_BYTES else "ignore")
            break
        except UnicodeDecodeError:
            return None
    lines = [ln.rstrip("\r")[:LINE_CHARS] for ln in text.split("\n")]
    shown = [ln for ln in lines[:TEXT_LINES]]
    return shown if any(s.strip() for s in shown) else ["(empty)"]


def describe(path):
    """{'kind': 'image'|'text'|'folder'|'other'|'missing', 'name', 'info': str,
    'text': str} - 'info' is one line (type, size, date), 'text' a few lines."""
    name = os.path.basename(path.rstrip("/\\")) or path
    try:
        st = os.stat(path)
    except OSError:
        return {"kind": "missing", "name": name, "info": "Can't read this one", "text": ""}
    when = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d %b %Y %H:%M")
    if os.path.isdir(path):
        try:
            with os.scandir(path) as it:
                count = 0
                for _ in it:
                    count += 1
                    if count > FOLDER_LIMIT:
                        break
            n = f"{FOLDER_LIMIT}+" if count > FOLDER_LIMIT else str(count)
            info = f"Folder, {n} items, changed {when}"
        except OSError:
            info = "Folder (can't be opened)"
        return {"kind": "folder", "name": name, "info": info, "text": ""}
    ext = os.path.splitext(name)[1].lower()
    base = f"{size_text(st.st_size)}, changed {when}"
    if ext in IMAGE_EXT:
        return {"kind": "image", "name": name, "info": f"Picture, {base}", "text": ""}
    kind = next((k for k, exts in KINDS.items() if ext in exts), "")
    if not kind:
        lines = _text_lines(path)
        if lines is not None:
            return {"kind": "text", "name": name, "info": f"Text, {base}", "text": "\n".join(lines)}
        kind = f"{ext[1:].upper()} file" if ext else "File"
    return {"kind": "other", "name": name, "info": f"{kind}, {base}", "text": ""}


def thumbnail_png(path, side=160):
    """PNG bytes of a small copy of a picture, or None. Opens JPEGs at reduced
    size so a 12 megapixel photo does not fill a phone's memory."""
    try:
        import io

        from PIL import Image
        with Image.open(path) as im:
            im.draft("RGB", (side * 2, side * 2))
            im = im.convert("RGBA")
            im.thumbnail((side, side))
            out = io.BytesIO()
            im.save(out, "PNG")
            return out.getvalue()
    except Exception:
        return None
