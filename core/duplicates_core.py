# core/duplicates_core.py - files with exactly the same contents, and removing the extra
# copies safely. No Kivy.
#
#   find(root, ...)          -> Result: groups of identical files, most space wasted first
#   spare_copies(group)      -> all but the one that looks like the original
#   remove(result, ticked)   -> to the trash; never the last copy, never a changed file
#   report(result)           -> the list as text, to copy
#
# Files count as identical only when their whole contents hash the same; names play no
# part. Sizes are compared first and the two ends of a file second, so most files are
# never read. Folders that belong to a program are left out unless asked for: their
# copies are needed where they are.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import os
import re
import shutil

from core.disk_usage_core import MAX_ENTRIES
from core.file_inspect_core import human_size

SET_ASIDE = "Srboli removed duplicates"      # where copies go when there is no trash
SKIP_FOLDERS = {SET_ASIDE, "Deleted files", "Deleted videos", "$RECYCLE.BIN",
                "System Volume Information"}
PROGRAM_FOLDERS = {"site-packages", "dist-packages", "node_modules", "__pycache__",
                   ".git", "steamapps", "AppData", "Program Files", "Program Files (x86)"}
# a folder holding one of these is an installed environment, or Windows itself
PROGRAM_MARKS = {"pyvenv.cfg", "conda-meta", "System32"}
REPORT_LIMIT = 200_000        # characters: a phone's clipboard fails on very long text
END = 65536                                  # bytes compared at each end
BLOCK = 1 << 20
# "photo (1).jpg", "photo - Copy.jpg", "photo_copy2.jpg"
_COPY_NAME = re.compile(r"( \(\d+\)|[ _-]+copy( ?\(?\d*\)?)?)$", re.IGNORECASE)


class Cancelled(Exception):
    pass


class Result:
    def __init__(self, root):
        self.root = root
        self.groups = []         # [(size, [paths, the one to keep first])]
        self.seen = {}           # path -> (size, mtime_ns) when it was read
        self.files = 0           # files looked at
        self.errors = 0
        self.programs = 0        # program folders left out
        self.stopped = ""        # "", "cancelled" or "limit"

    @property
    def wasted(self):
        return sum(size * (len(paths) - 1) for size, paths in self.groups)


def _candidates(result, hidden, min_size, cancelled, max_entries, same_folder,
                programs):
    """{(size, folder or ""): [paths]} of every ordinary file under the root."""
    by_size = {}
    stack = [result.root]
    try:
        root_dev = os.stat(result.root).st_dev
    except OSError:
        root_dev = None
    while stack and not result.stopped:
        folder = stack.pop()
        if cancelled():
            raise Cancelled
        try:
            with os.scandir(folder) as it:
                entries = list(it)
        except OSError:
            result.errors += 1
            continue
        # the folder that was chosen is searched whatever it is
        if not programs and folder != result.root and any(
                e.name in PROGRAM_MARKS for e in entries):
            result.programs += 1
            continue
        for entry in entries:
            try:
                if entry.is_symlink() or (not hidden and entry.name.startswith(".")):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name in SKIP_FOLDERS:
                        continue
                    if not programs and entry.name in PROGRAM_FOLDERS:
                        result.programs += 1
                        continue
                    dev = entry.stat(follow_symlinks=False).st_dev
                    if not (root_dev and dev and dev != root_dev):     # another drive
                        stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    size = entry.stat(follow_symlinks=False).st_size
                    if size >= min_size:
                        key = (size, folder if same_folder else "")
                        by_size.setdefault(key, []).append(entry.path)
                        result.files += 1
            except OSError:
                result.errors += 1
            if result.files >= max_entries:
                result.stopped = "limit"
                break
    return by_size


def _hash(path, size, whole, cancelled):
    h = hashlib.blake2b(digest_size=32)
    with open(path, "rb") as f:
        if not whole:
            h.update(f.read(END))
            if size > END:
                f.seek(max(END, size - END))
                h.update(f.read(END))
        else:
            while True:
                block = f.read(BLOCK)
                if not block:
                    break
                h.update(block)
                if cancelled():
                    raise Cancelled
    return h.digest()


def keep_order(path, mtime_ns=0):
    """Sorts the most likely original first: not named like a copy, then nearest the
    top, then oldest."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return (bool(_COPY_NAME.search(stem)), path.count(os.sep), mtime_ns, len(stem), path)


def find(root, hidden=False, min_size=1, progress=None, cancelled=None,
         max_entries=MAX_ENTRIES, same_folder=False, programs=False):
    """progress(text) is called now and then; cancelled() -> True stops early, keeping
    the groups already confirmed. same_folder: only copies lying side by side count, so
    a song kept in "all" and again in a playlist's folder is not a duplicate. programs:
    also search folders that belong to programs."""
    cancelled = cancelled or (lambda: False)
    say = progress or (lambda text: None)
    root = os.path.abspath(os.path.expanduser(root))
    if not os.path.isdir(root):
        raise NotADirectoryError("That isn't a folder.")
    result = Result(root)
    try:
        say("Listing files...")
        by_size = _candidates(result, hidden, max(1, min_size), cancelled, max_entries,
                              same_folder, programs)
        keys = sorted((k for k, paths in by_size.items() if len(paths) > 1), reverse=True)
        total = sum(len(by_size[k]) for k in keys)
        done = 0
        for key in keys:                         # biggest first: stopping early is useful
            size = key[0]
            ends, inodes = {}, set()
            for path in by_size[key]:
                done += 1
                if done % 50 == 0 or size > 50 * BLOCK:
                    say(f"Comparing {done:,} of {total:,} files that have a size twin...")
                if cancelled():
                    raise Cancelled
                try:
                    st = os.stat(path)
                    if st.st_ino:                # two names for one file take no extra room
                        if (st.st_dev, st.st_ino) in inodes:
                            continue
                        inodes.add((st.st_dev, st.st_ino))
                    ends.setdefault(_hash(path, size, False, cancelled), []).append(
                        (path, st.st_mtime_ns))
                except OSError:
                    result.errors += 1
            for twins in ends.values():
                if len(twins) < 2:
                    continue
                whole = {}
                for path, mtime in twins:
                    try:
                        key = (b"" if size <= 2 * END          # the ends were all of it
                               else _hash(path, size, True, cancelled))
                        whole.setdefault(key, []).append((path, mtime))
                    except OSError:
                        result.errors += 1
                for same in whole.values():
                    if len(same) > 1:
                        same.sort(key=lambda p: keep_order(*p))
                        result.groups.append((size, [p for p, _m in same]))
                        result.seen.update({p: (size, m) for p, m in same})
    except Cancelled:
        result.stopped = "cancelled"
    result.groups.sort(key=lambda g: g[0] * (len(g[1]) - 1), reverse=True)
    return result


def spare_copies(group):
    return group[1][1:]


def report(result, limit=REPORT_LIMIT):
    """Every set with its paths, most space wasted first, cut off at `limit`."""
    count = len(result.groups)
    lines = [f"Duplicates in {result.root}: {count:,} set{'s' if count != 1 else ''}, "
             f"{human_size(result.wasted)} in extra copies"]
    length = len(lines[0])
    for n, (size, paths) in enumerate(result.groups):
        block = [f"\n{len(paths)} copies, {human_size(size)} each"]
        block += ["  " + os.path.relpath(p, result.root) for p in paths]
        length += sum(len(line) + 1 for line in block)
        if length > limit:
            lines.append(f"\n... and {count - n:,} more sets.")
            break
        lines += block
    return "\n".join(lines)


def _unchanged(result, path):
    try:
        st = os.stat(path)
    except OSError:
        return False
    return (st.st_size, st.st_mtime_ns) == result.seen.get(path)


def _trash(path):
    """True when the system's trash took it."""
    try:
        import send2trash
        send2trash.send2trash(path)
        return True
    except Exception:            # not installed (phones), or no trash on this drive
        return False


def _set_aside(path, root):
    target = os.path.join(root, SET_ASIDE, os.path.relpath(path, root))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    base, ext = os.path.splitext(target)
    n = 2
    while os.path.exists(target):
        target, n = f"{base} ({n}){ext}", n + 1
    shutil.move(path, target)


def remove(result, ticked, trash=_trash):
    """Removes the ticked paths, group by group, keeping at least one unchanged copy of
    each. -> (removed paths, bytes, set_aside count, [why something was left])."""
    ticked = set(ticked)
    removed, freed, aside, left = [], 0, 0, []
    for size, paths in result.groups:
        chosen = [p for p in paths if p in ticked]
        if not chosen:
            continue
        if not any(p not in ticked and _unchanged(result, p) for p in paths):
            left.append(f"{os.path.basename(chosen[0])}: no other copy would be left")
            continue
        for path in chosen:
            if not _unchanged(result, path):
                left.append(f"{os.path.basename(path)}: it changed or moved since the search")
                continue
            try:
                if not trash(path):
                    _set_aside(path, result.root)
                    aside += 1
                removed.append(path)
                freed += size
            except OSError as e:
                left.append(f"{os.path.basename(path)}: {e.strerror or e}")
    gone = set(removed)
    result.groups = [(s, [p for p in paths if p not in gone]) for s, paths in result.groups]
    result.groups = [g for g in result.groups if len(g[1]) > 1]
    return removed, freed, aside, left
