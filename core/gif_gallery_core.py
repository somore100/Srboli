# core/gif_gallery_core.py - a library of GIFs and stickers, and "flood": copies of them put
# into the gallery for as long as you need them. No Kivy.
# Cleanup removes only what flood put there and what has not been changed since.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import json
import os
import shutil
import time

from core.archive_core import free_name

EXTENSIONS = (".gif", ".webp", ".png", ".jpg", ".jpeg")
SORTS = ("my order", "newest", "name", "most used")
FLOOD_NAME = "Srboli Flood"


def is_picture_name(name):
    return (name or "").lower().endswith(EXTENSIONS)


def _clean(name):
    return "".join(c for c in name if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(". ")


class Library:
    def __init__(self, folder):
        self.folder = folder
        self.index = os.path.join(folder, "index.json")
        os.makedirs(folder, exist_ok=True)
        try:
            with open(self.index, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        self.entries = [e for e in data.get("entries", [])
                        if os.path.isfile(os.path.join(folder, e.get("file", "")))]
        self.flooded = data.get("flooded", {})            # full path -> [size, mtime_ns, hash]

    def save(self):
        part = self.index + ".part"
        with open(part, "w", encoding="utf-8") as f:
            json.dump({"entries": self.entries, "flooded": self.flooded}, f)
        os.replace(part, self.index)

    def path(self, entry):
        return os.path.join(self.folder, entry["file"])

    def preview(self, entry, side):
        """A picture no bigger than `side` to show on screen: a phone camera's photo at
        full size would fill the memory. Small ones (and any it cannot read) as they are."""
        source = self.path(entry)
        small = os.path.join(self.folder, "previews", f"{entry['hash'][:24]}_{side}.png")
        if os.path.isfile(small):
            return small
        try:
            from PIL import Image, ImageOps
            with Image.open(source) as im:
                if max(im.size) <= side:
                    return source
                im.draft("RGB", (side, side))
                out = ImageOps.exif_transpose(im)
                out.thumbnail((side, side))
                os.makedirs(os.path.dirname(small), exist_ok=True)
                out.convert("RGBA").save(small)
        except Exception:
            return source
        return small

    def add(self, paths):
        """Copy pictures in. Returns (added, already there, not pictures or unreadable)."""
        known = {e["hash"] for e in self.entries}
        added, twice, bad = 0, 0, 0
        for source in paths:
            if not is_picture_name(source):
                bad += 1
                continue
            try:
                with open(source, "rb") as f:
                    digest = hashlib.sha256(f.read()).hexdigest()
                if digest in known:
                    twice += 1
                    continue
                name, ext = os.path.splitext(os.path.basename(source))
                target = free_name(self.folder, _clean(name) or "sticker", ext.lower())
                shutil.copyfile(source, target)
            except OSError:
                bad += 1
                continue
            known.add(digest)
            self.entries.append({"file": os.path.basename(target), "hash": digest,
                                 "name": os.path.splitext(os.path.basename(target))[0],
                                 "favorite": False, "added": time.time(), "uses": 0})
            added += 1
        self.save()
        return added, twice, bad

    def items(self, query="", favorites=False, sort="my order"):
        words = query.lower().split()
        out = [e for e in self.entries if (e["favorite"] or not favorites)
               and all(w in e["name"].lower() for w in words)]
        if sort == "newest":
            out.sort(key=lambda e: -e["added"])
        elif sort == "name":
            out.sort(key=lambda e: e["name"].lower())
        elif sort == "most used":
            out.sort(key=lambda e: -e["uses"])
        return out

    def rename(self, entry, name):
        entry["name"] = name.strip() or entry["name"]
        self.save()

    def favorite(self, entry):
        entry["favorite"] = not entry["favorite"]
        self.save()

    def used(self, entry):
        entry["uses"] += 1
        self.save()

    def move(self, entry, step):
        """Earlier (-1) or later (+1) in "my order"."""
        i = self.entries.index(entry)
        j = max(0, min(len(self.entries) - 1, i + step))
        self.entries.insert(j, self.entries.pop(i))
        self.save()

    def delete(self, entry):
        try:
            os.remove(self.path(entry))
        except OSError:
            pass
        previews = os.path.join(self.folder, "previews")
        if os.path.isdir(previews):
            for name in os.listdir(previews):
                if name.startswith(entry["hash"][:24]):
                    os.remove(os.path.join(previews, name))
        self.entries.remove(entry)
        self.save()

    def copy_out(self, entry, folder):
        """A copy under the entry's name in `folder`; returns its path."""
        os.makedirs(folder, exist_ok=True)
        ext = os.path.splitext(entry["file"])[1]
        target = free_name(folder, _clean(entry["name"]) or "sticker", ext)
        shutil.copyfile(self.path(entry), target)
        return target

    # -- flood -------------------------------------------------------------
    def _ours(self, path):
        try:
            st = os.stat(path)
        except OSError:
            return False
        return self.flooded.get(path, [])[:2] == [st.st_size, st.st_mtime_ns]

    def in_gallery(self):
        return [p for p in self.flooded if self._ours(p)]

    def copy_in_gallery(self, entry, folder):
        """The flood copy of this entry in `folder`, or ""."""
        return next((p for p in self.in_gallery() if os.path.dirname(p) == folder
                     and self.flooded[p][2] == entry["hash"]), "")

    def flood(self, entries, folder):
        """Copy `entries` into `folder`; the first gets the newest date, so galleries
        that sort by date show them in this order. Returns the new paths."""
        now = time.time()
        made = []
        try:
            for n, entry in enumerate(entries):
                if self.copy_in_gallery(entry, folder):
                    continue
                target = self.copy_out(entry, folder)
                try:
                    os.utime(target, (now - n, now - n))
                except OSError:
                    pass                             # only the order is lost
                st = os.stat(target)
                self.flooded[target] = [st.st_size, st.st_mtime_ns, entry["hash"]]
                made.append(target)
        finally:
            self.save()                          # even half a flood can be cleaned up
        return made

    def cleanup(self):
        """Delete what flood made. Returns (paths removed, paths left because changed)."""
        removed, kept = [], []
        for path in list(self.flooded):
            if self._ours(path):
                try:
                    os.remove(path)
                except OSError:
                    kept.append(path)
                    continue                     # still listed: try again later
                removed.append(path)
            elif os.path.exists(path):
                kept.append(path)                # the user's now
            del self.flooded[path]
        for folder in {os.path.dirname(p) for p in removed}:
            if os.path.basename(folder) == FLOOD_NAME:
                try:
                    os.rmdir(folder)             # only when empty
                except OSError:
                    pass
        self.save()
        return removed, kept
