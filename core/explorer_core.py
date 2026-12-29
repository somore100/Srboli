# core/explorer_core.py - the File Explorer's listing and file actions. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil

from core import file_safety, locations, video_player_core

LIMIT = 300                 # rows drawn at once; searching narrows a bigger folder
DELETED_DIR = "Deleted files"


def span(order, anchor, target):
    """Everything from `anchor` to `target` in `order`, both ends included, whichever comes
    first. Without a usable anchor: just the target."""
    if target not in order:
        return []
    if anchor not in order:
        return [target]
    a, b = sorted((order.index(anchor), order.index(target)))
    return order[a:b + 1]


def places(home=None):
    """[(name, path)] shortcuts that exist on this machine."""
    home = home or os.path.expanduser("~")
    out = [("Home", home)]
    for name in ("Desktop", "Documents", "Download", "Downloads", "Pictures", "DCIM",
                 "Music", "Videos", "Movies"):
        p = os.path.join(home, name)
        if os.path.isdir(p):
            out.append((name, p))
    return out


def listing(folder, query="", hidden=False, limit=LIMIT):
    """-> (entries, total). entries: (name, path, is_dir, size); folders first.
    Raises OSError when the folder can't be read."""
    q = query.strip().lower()
    found = []
    with os.scandir(folder) as it:
        for e in it:
            if (not hidden and e.name.startswith(".")) or (q and q not in e.name.lower()):
                continue
            try:
                is_dir = e.is_dir()
                size = 0 if is_dir else e.stat().st_size
            except OSError:
                is_dir, size = False, 0
            found.append((e.name, e.path, is_dir, size))
    found.sort(key=lambda x: (not x[2], x[0].lower()))
    return found[:limit], len(found)


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024.0


def free_name(folder, name):
    """folder/name, or folder/name (2).ext ... - nothing is ever overwritten."""
    base, ext = os.path.splitext(name)
    path, n = os.path.join(folder, name), 2
    while os.path.lexists(path):
        path, n = os.path.join(folder, f"{base} ({n}){ext}"), n + 1
    return path


def _usable(name):
    name = name.strip()
    if not name or name in (".", "..") or os.path.basename(name) != name or "\\" in name:
        raise ValueError("That is not a usable name.")
    return name


def new_folder(folder, name):
    target = os.path.join(folder, _usable(name))
    if os.path.lexists(target):
        raise ValueError("Something with that name is already there.")
    os.mkdir(target)
    return target


def rename(path, name):
    target = os.path.join(os.path.dirname(path), _usable(name))
    if target != path:
        if os.path.lexists(target):
            raise ValueError("Something with that name is already there.")
        os.rename(path, target)
    return target


def _copy_plain(source, target):
    """Contents only, in order: phones refuse dates, permissions and writing out of order."""
    if os.path.isdir(source):
        os.mkdir(target)
        for name in os.listdir(source):
            _copy_plain(os.path.join(source, name), os.path.join(target, name))
    else:
        with open(source, "rb") as src, open(target, "wb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)
        if os.path.getsize(target) != os.path.getsize(source):
            raise OSError("the copy is not complete")


def paste(source, folder, move=False):
    """Copy or move a file or folder into `folder`. Returns the new path."""
    if not os.path.lexists(source):
        raise ValueError("The file to paste is no longer there.")
    real_src, real_dst = os.path.realpath(source), os.path.realpath(folder)
    if os.path.isdir(source) and (real_dst == real_src or real_dst.startswith(real_src + os.sep)):
        raise ValueError("A folder can't be put inside itself.")
    if move and os.path.dirname(os.path.abspath(source)) == os.path.abspath(folder):
        return source
    target = free_name(folder, os.path.basename(source.rstrip("/\\")))
    if locations.is_remote(source) or locations.is_remote(folder):
        _copy_plain(source, target)
        if move:                            # only after everything arrived
            shutil.rmtree(source) if os.path.isdir(source) else os.remove(source)
        return target
    if move:
        # across disks this copies, then deletes: the copy goes to the drive first
        shutil.move(source, target, copy_function=file_safety.durable_copy)
    elif os.path.isdir(source):
        shutil.copytree(source, target, symlinks=True)
    else:
        shutil.copy2(source, target)
    return target


def delete(path):
    """Recoverably: to the trash, else into a 'Deleted files' folder next to it."""
    return video_player_core.trash(path, DELETED_DIR)
