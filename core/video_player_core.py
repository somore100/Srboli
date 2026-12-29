# core/video_player_core.py - the Video Player's queue and file actions. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil

VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".3gp",
              ".mts", ".m2ts", ".mpg", ".mpeg")
DELETED_DIR = "Deleted videos"


def is_stream(path):
    """A .ts file is either a video stream or TypeScript source. A stream is cut into
    188 byte packets that each start with "G"."""
    try:
        with open(path, "rb") as f:
            head = f.read(377)
    except OSError:
        return False
    return len(head) == 377 and head[0] == head[188] == head[376] == 0x47


def is_video(path):
    name = str(path).lower()
    return name.endswith(VIDEO_EXTS) or (name.endswith(".ts") and is_stream(path))


def videos_in(folder):
    """The videos directly inside `folder`, by name."""
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError:
        return []
    paths = [os.path.join(folder, n) for n in names]
    return [p for p in paths if os.path.isfile(p) and is_video(p)]


class Queue:
    def __init__(self):
        self.items = []
        self.index = -1          # -1: nothing chosen yet

    def add(self, paths):
        """Add videos (folders are opened one level). Returns how many were new."""
        new = 0
        for p in paths:
            for f in (videos_in(p) if os.path.isdir(p) else [p]):
                if is_video(f) and os.path.isfile(f) and f not in self.items:
                    self.items.append(f)
                    new += 1
        if self.index < 0 and self.items:
            self.index = 0
        return new

    @property
    def current(self):
        return self.items[self.index] if 0 <= self.index < len(self.items) else None

    def select(self, i):
        if 0 <= i < len(self.items):
            self.index = i
        return self.current

    def step(self, by):
        """Move forward / back. None (and no move) past either end."""
        i = self.index + by
        if not 0 <= i < len(self.items):
            return None
        self.index = i
        return self.current

    def drop(self):
        """Take the current video off the list; the next one takes its place."""
        if self.current is not None:
            del self.items[self.index]
            self.index = min(self.index, len(self.items) - 1)
        return self.current

    def remove(self, i):
        """Take one video off the list; the file stays. The chosen one stays chosen."""
        if not 0 <= i < len(self.items):
            return
        del self.items[i]
        if i < self.index:
            self.index -= 1
        else:
            self.index = min(self.index, len(self.items) - 1)

    def clear(self):
        self.items, self.index = [], -1

    def rename(self, new_name):
        """Rename the current file, keeping its extension. -> (ok, message)"""
        path = self.current
        if path is None:
            return False, "Nothing to rename."
        name = new_name.strip()
        if not name or name in (".", "..") or os.path.basename(name) != name or "\\" in name:
            return False, "That is not a usable file name."
        ext = os.path.splitext(path)[1]
        if not name.lower().endswith(ext.lower()):
            name += ext
        target = os.path.join(os.path.dirname(path), name)
        if target == path:
            return True, "Same name."
        if os.path.exists(target):
            return False, "A file with that name is already there."
        try:
            os.rename(path, target)
        except OSError as e:
            return False, str(e)
        self.items[self.index] = target
        return True, f"Renamed to {name}"

    def delete(self):
        """Remove the current file, recoverably: the system trash where there is
        one, else a 'Deleted videos' folder next to it. -> (ok, message)"""
        path = self.current
        if path is None:
            return False, "Nothing to delete."
        try:
            where = trash(path)
        except OSError as e:
            return False, str(e)
        self.drop()
        return True, f"Moved to {where}: {os.path.basename(path)}"


def trash(path, fallback=DELETED_DIR):
    try:
        import send2trash
        send2trash.send2trash(path)
        return "the trash"
    except ImportError:
        pass
    except Exception:          # no trash on this drive: fall back to the folder
        pass
    folder = os.path.join(os.path.dirname(path), fallback)
    os.makedirs(folder, exist_ok=True)
    base, ext = os.path.splitext(os.path.basename(path))
    target, n = os.path.join(folder, base + ext), 2
    while os.path.exists(target):
        target, n = os.path.join(folder, f"{base} ({n}){ext}"), n + 1
    shutil.move(path, target)
    return f"'{fallback}'"
