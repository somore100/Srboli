# core/open_with_core.py - what Srboli does with a file (or text) another app
# hands it ("Open with Srboli", "Share to Srboli"). Pure Python, no Kivy or
# Android: the Android side is core/android_intent.py.
#
# An incoming item is a dict:
#   {"kind": "file", "path": <local copy>, "name": "song.mp3", "mime": "audio/mpeg"}
#   {"kind": "text", "text": "..."}            (shared text)
# plan(item) -> (route, action): which tool opens it and how.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import mimetypes
import os

TEXT_EXT = {"txt", "md", "markdown", "log", "csv", "tsv", "json", "xml", "yml", "yaml",
            "ini", "cfg", "conf", "py", "js", "html", "css", "sh", "srt", "tex"}
MAX_TEXT_BYTES = 2_000_000          # bigger "text" goes to the inspector (hex/preview)

from core import archive_core
from core import converter_core
from core import image_view_core
from core import media_view_core
from core.video_player_core import is_video


def _ext(name):
    return os.path.splitext(name or "")[1].lower().lstrip(".")


def is_texty(name, mime=""):
    return (mime or "").startswith("text/") or _ext(name) in TEXT_EXT


def plan(item, size=None):
    """(route, action) for an incoming item.
    Shared text -> Text Workbench; text files -> Text Editor; anything else
    -> File Inspector (type, checksums, preview works for every file)."""
    if item.get("kind") == "text":
        return "text_workbench", "set_text"
    r, action, _label = choices(item, size)[0]
    return r, action


AUDIO_EXT = {"mp3", "wav", "ogg", "flac", "m4a", "aac", "opus", "oga"}

ROUTE_LABELS = {
    "image_viewer": ("open_path", "View the picture"),
    "media_viewer": ("open_path", "Open all together in Media Player"),
    "music": ("play", "Play in Music Player"),
    "video": ("play", "Play in Video Player"),
    "text_editor": ("open_path", "Open in Text Editor"),
    "text_workbench": ("set_text", "Open in Text Workbench"),
    "sticker": ("use", "Make a sticker or GIF"),
    "converter": ("add", "Convert to another format"),
    "file_inspector": ("inspect", "Inspect the file (type, size, checksums)"),
    "archive": ("open_path", "Look inside or extract"),
}


def _is_picture(name, mime):
    if converter_core.kind_of(name) == "svg":
        return False                            # the sticker maker cannot draw those
    return (mime or "").startswith("image/") or converter_core.kind_of(name) == "image"


def _convertible(name):
    """The converter can really do something with it here (no ffmpeg on a phone)."""
    targets = converter_core.targets_for(name)
    return any(not converter_core.unavailable_reason(name, t) for t in targets)


MANY = ("music", "video", "converter", "image_viewer", "media_viewer")   # take several at once


def taken(route, item):
    """The paths this tool gets: the file, and those of a several-file hand-over that
    it can take too."""
    if item.get("kind") != "file":
        return []
    if route == "media_viewer":
        return media_view_core.media([item["path"], *item.get("more", [])])
    out = [item["path"]]
    for path in item.get("more", []) if route in MANY else []:
        other = {"kind": "file", "path": path, "name": os.path.basename(path),
                 "mime": mimetypes.guess_type(path)[0] or ""}
        if route in [r for r, _a, _t in choices(other)]:
            out.append(path)
    return out


def choices(item, size=None, removed=()):
    """What Srboli can do with an incoming item, best first:
    [(route, action, button text), ...]. The first is what plan() picks.
    Tools the user removed are left out."""
    if item.get("kind") == "text":
        routes = ["text_workbench"]
    else:
        name, mime = item.get("name", ""), item.get("mime", "")
        routes = ["archive"] if archive_core.is_archive_name(name) else []
        if _ext(name) in AUDIO_EXT or (mime or "").startswith("audio/"):
            routes.append("music")
        if is_video(item.get("path") or name) or (mime or "").startswith("video/"):
            routes.append("video")
        if image_view_core.is_viewable(name) and "video" not in routes:
            routes.append("image_viewer")
        if is_texty(name, mime) and (size is None or size <= MAX_TEXT_BYTES):
            routes.append("text_editor")
        extra = ["sticker"] if "video" in routes or _is_picture(name, mime) else []
        if _convertible(name):
            extra.append("converter")
        # the first one is the default: without a player or editor that is the inspector
        routes = routes + extra + ["file_inspector"] if routes else ["file_inspector"] + extra
        if item.get("more"):
            together = media_view_core.media([item.get("path") or name, *item["more"]])
            if len(together) > 1:       # first choice when they differ in kind
                routes.insert(0 if media_view_core.mixed(together) else 1, "media_viewer")
    return [(r,) + ROUTE_LABELS[r] for r in routes if r not in removed]


def wants_original(name, mime, size, limit):
    """Should a shared file be opened where it lies instead of copied first? A picture
    always (its folder can then be leafed through), a video or a sound when it is too
    big to copy. Nothing that a tool edits in place."""
    if image_view_core.is_image(name) or (mime or "").startswith("image/"):
        return True
    media = (mime or "").startswith(("video/", "audio/")) or is_video(name) \
        or _ext(name) in AUDIO_EXT
    return media and size > limit


def storage_path(link):
    """The everyday path of an open file on a phone, or "" when it is not in shared
    storage (the system names it under /mnt/... there too)."""
    for mark in ("/emulated/0/",):
        if mark in link:
            return "/storage/emulated/0/" + link.split(mark, 1)[1]
    return link if link.startswith("/storage/") else ""


def copy_limit(free, least, most=2 * 1024 ** 3, spare=500 * 1024 ** 2):
    """How big a shared file may be copied with `free` bytes of room."""
    return max(least, min(most, free - spare))


def safe_name(name, default="shared_file"):
    """A file name that is safe to create in our cache folder."""
    name = os.path.basename((name or "").replace("\\", "/")).strip().strip(".")
    name = "".join(c for c in name if c not in '<>:"|?*\x00' and ord(c) >= 32)
    return name[:120] or default


def unique_path(folder, name):
    """folder/name, or folder/name (2).ext when that exists."""
    base, ext = os.path.splitext(safe_name(name))
    path = os.path.join(folder, base + ext)
    n = 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return path


def is_audio(item):
    """True for a file another app sent that is a sound (the mini player takes it)."""
    if item.get("kind") != "file":
        return False
    return (_ext(item.get("name", "") or item.get("path", "")) in AUDIO_EXT
            or (item.get("mime", "") or "").startswith("audio/"))
