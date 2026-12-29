# core/transfer_core.py - the engine behind Fast Transfer (parallel copy/move of
# many files). Kivy-free so it can be tested and reused; the screen only adds
# the buttons.
#
# SCOPE NOTE (a recorded design decision): this is for MANY SMALLER FILES
# (extracted projects, photo dumps, source trees) - not a general "faster than
# the file manager" claim. A handful of very large files, or a destination on
# a spinning disk that has to seek between simultaneous writes, can transfer
# SLOWER this way than one at a time.
#
# How it works: the file list is collected up front, then up to N files are in
# flight at once on a thread pool (a rolling window, not rigid batches). The
# threads spend nearly all their time waiting on disk or network I/O, so this
# is not CPU-bound and the CPU core count is irrelevant. What matters is how
# many requests the destination can serve at once: SSD / NVMe / network shares
# gain up to roughly 4-16 workers and then flatten; more than that only adds
# queueing. So the worker count is capped (WORKER_HARD_LIMIT) and a real
# measurement, autotune(), replaces guessing.
#
# Every file passes the "is it finished?" check in core/file_safety.py. Files
# not touched for a while (nearly all of them) pass with one stat() and no
# sleeping; before this, every file paid ~0.45 s of sleeping, which made
# "more workers" look like a big win only because they overlapped the sleeps.
# A run has three steps:
#   1. plan(): decide every destination name before anything is written, so no two
#      files can land on one, and apply the rules for files that are already there
#      (compared by contents, not only by name);
#   2. copy (or rename, for a move on one disk), several files at once;
#   3. check(): read every copy back from the disk and compare it with the original.
#      A move across disks removes an original only after its copy passed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import errno
import os
import platform
import shutil
import tempfile
import time
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor, as_completed

from core import file_safety

WORKER_SOFT_LIMIT = 16        # above this: warn that it won't help
WORKER_HARD_LIMIT = 64        # above this: clamped
TRANSFER_SETTLE_SECONDS = file_safety.SETTLE_SECONDS
TRANSFER_MAX_WAIT = 120.0     # skip a file that stays in use this long
TEMP_MARK = ".srboli-part"    # file_safety's temp name marker; never transferred

TUNE_WORKERS = (1, 2, 4, 8, 16)
TUNE_MAX_FILES = 48
TUNE_MAX_BYTES = 64 * 1024 * 1024
TUNE_MIN_FILES = 8            # fewer than this and the result means nothing
TUNE_TOLERANCE = 0.10         # "as fast as the best" = within 10 %
TUNE_REPEATS = 2              # best of two runs per setting

# what to do about files that are already at the destination
SAME = ("skip", "replace", "both")                 # same name, same contents
DIFFERENT = ("both", "replace", "newer", "skip")   # same name, other contents
# other_names: also skip a file whose contents are there under another name
# drop_same:   when moving, remove the original of a file that is already there
Rules = namedtuple("Rules", "same different other_names drop_same",
                   defaults=("skip", "both", False, False))


def clamp_workers(value):
    """-> (workers, warning or None). Always at least 1, at most the hard limit."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 1
    n = max(1, n)
    if n > WORKER_HARD_LIMIT:
        return WORKER_HARD_LIMIT, (f"{n} is more than is ever useful - using "
                                   f"{WORKER_HARD_LIMIT}.")
    if n > WORKER_SOFT_LIMIT:
        return n, (f"{n} workers rarely beats {WORKER_SOFT_LIMIT}: the disk "
                   "serves only so many requests at once, and extra workers "
                   "just queue. Try Auto-tune.")
    return n, None


# ── finding the files ────────────────────────────────────────────────────────
def collect_files_with_relpaths(source, recursive=True, problems=None):
    """[(abs_path, rel_path), ...] for every regular file under `source`
    (rel_path rebuilds the folder structure under the destination). Temporary
    files left by an interrupted safe copy are skipped. What can't be looked at
    is named in `problems`, so it is never silently missing."""
    problems = [] if problems is None else problems

    def unreadable(e):
        problems.append(f"{e.filename}: could not be read ({e.strerror or e})")

    pairs = []
    if recursive:
        for root, dirs, files in os.walk(source, onerror=unreadable):
            for name in dirs:
                if os.path.islink(os.path.join(root, name)):
                    problems.append(f"{os.path.join(root, name)}: a link to a folder, "
                                    "not followed")
            for name in files:
                if TEMP_MARK in name:
                    continue
                abs_path = os.path.join(root, name)
                pairs.append((abs_path, os.path.relpath(abs_path, source)))
    else:
        try:
            names = os.listdir(source)
        except OSError as e:
            unreadable(e)
            return pairs
        for name in names:
            abs_path = os.path.join(source, name)
            if TEMP_MARK not in name and os.path.isfile(abs_path):
                pairs.append((abs_path, name))
    return pairs


def empty_folders(source):
    """Folders with nothing in them, relative to source (they would be forgotten)."""
    return [os.path.relpath(root, source) for root, dirs, files in os.walk(source)
            if not dirs and not files and root != source]


def tidy_source(source):
    """After a move: remove the folders inside source that are now empty."""
    for root, _dirs, _files in os.walk(source, topdown=False):
        if root != source:
            try:
                os.rmdir(root)                  # only works on an empty one
            except OSError:
                pass


def nesting_problem(source, dest, recursive=True):
    """'' when source and dest can be used together, else why not."""
    a, b = os.path.realpath(source), os.path.realpath(dest)
    if os.path.normcase(a) == os.path.normcase(b):
        return "Source and destination can't be the same folder."
    if recursive and os.path.normcase(b).startswith(os.path.normcase(a.rstrip(os.sep)) + os.sep):
        return "The destination is inside what you are copying. Choose a folder outside it."
    return ""


def space_needed(items, mode, dest_root):
    """(bytes to be written, bytes free there or None) for a planned run."""
    folder = os.path.abspath(dest_root)
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    total = 0
    for item in items:
        if item["action"] in ("skip", "error"):
            continue
        # a move within one disk writes nothing
        if not (mode == "move" and file_safety._same_device(item["src"], os.path.join(folder, "x"))):
            total += item["size"]
    try:
        return total, shutil.disk_usage(folder).free
    except OSError:
        return total, None


# ── planning: every name decided before anything is written ──────────────────
def same_content(a, b):
    return (os.path.getsize(a) == os.path.getsize(b)
            and file_safety.disk_hash(a) == file_safety.disk_hash(b))


def _by_size(folder):
    found = {}
    for root, _dirs, files in os.walk(folder):
        for name in files:
            if TEMP_MARK not in name:
                path = os.path.join(root, name)
                try:
                    found.setdefault(os.path.getsize(path), []).append(path)
                except OSError:
                    pass
    return found


def plan(pairs, dest_root, rules=Rules(), workers=4, stop_check=None, progress=None):
    """[item] in the order of pairs: {"src", "rel", "dst", "size", "action": "copy" |
    "replace" | "skip" | "error", "why", "same": it is already there, identical}."""
    stopped = lambda: bool(stop_check and stop_check())

    def look(pair):
        src, dst = pair[0], os.path.join(dest_root, pair[1])
        try:
            size = os.path.getsize(src)
            if stopped():
                return size, "stopped"
            if os.path.isfile(dst):
                if os.path.samefile(src, dst):
                    return size, "itself"
                return size, "same" if same_content(src, dst) else "differs"
            return size, "blocked" if os.path.lexists(dst) else "free"
        except OSError as e:
            return 0, f"error: {e}"

    looked = []
    with ThreadPoolExecutor(max_workers=clamp_workers(workers)[0]) as pool:
        for found in pool.map(look, pairs):
            looked.append(found)
            if progress:
                progress(len(looked), len(pairs))

    def newer(src, dst):
        try:
            return os.path.getmtime(src) > os.path.getmtime(dst) + 1
        except OSError:
            return False

    # a file that is about to be overwritten with something else proves nothing
    changing = {os.path.realpath(os.path.join(dest_root, rel))
                for (src, rel), (_size, found) in zip(pairs, looked)
                if found == "differs" and (rules.different == "replace" or (
                    rules.different == "newer" and newer(src, os.path.join(dest_root, rel))))}
    there = _by_size(dest_root) if rules.other_names else {}
    hashes, sources = {}, {os.path.realpath(a) for a, _r in pairs}
    taken, items = set(), []

    def hash_of(path):
        if path not in hashes:
            hashes[path] = file_safety.disk_hash(path)
        return hashes[path]

    def free_name(path):
        base, ext = os.path.splitext(path)
        name, n = path, 0
        while os.path.lexists(name) or name.casefold() in taken:
            n += 1
            name = f"{base} ({n}){ext}"
        return name

    def elsewhere(src, size):
        for other in there.get(size, []):
            try:
                real = os.path.realpath(other)
                if real not in sources and real not in changing and hash_of(other) == hash_of(src):
                    return other
            except OSError:
                pass
        return None

    for (src, rel), (size, found) in zip(pairs, looked):
        wanted = os.path.join(dest_root, rel)
        item = {"src": src, "rel": rel, "dst": wanted, "size": size, "action": "copy",
                "why": "", "same": False}
        items.append(item)
        if found == "stopped":
            item.update(action="skip", why="stopped")
            continue
        if found.startswith("error"):
            item.update(action="error", why=found[7:])
            continue
        if found == "itself":
            item.update(action="skip", why="it is the same file")
        elif found == "same":
            if rules.same == "skip":
                item.update(action="skip", why="already there, identical", same=True)
            elif rules.same == "replace":
                item["action"] = "replace"
        elif found == "differs":
            if rules.different == "replace":
                item["action"] = "replace"
            elif rules.different == "newer":
                if newer(src, wanted):
                    item["action"] = "replace"
                else:
                    item.update(action="skip", why="the one there is as new or newer")
            elif rules.different == "skip":
                item.update(action="skip", why="a different file has that name")
        elif found == "free" and rules.other_names:
            twin = elsewhere(src, size)
            if twin:
                item.update(action="skip", same=True, dst=twin,
                            why=f"already there as {os.path.relpath(twin, dest_root)}")
        if item["action"] == "skip":
            continue
        # never two files to one name, and never over something still to be copied
        if item["action"] == "replace" and (wanted.casefold() in taken
                                            or os.path.realpath(wanted) in sources):
            item["action"] = "copy"
        if item["action"] == "copy":
            item["dst"] = free_name(wanted)
        taken.add(item["dst"].casefold())
    return items


def detect_rotational(path):
    """Best-effort: True/False if we can tell the disk backing `path` is a
    spinning hard drive, None if we can't (non-Linux, network mount, container
    without /sys). Never raises.

    CAVEAT: virtualised disks (VMs, some containers) often report
    rotational=1 even when the real storage is an SSD/NVMe. Treat True as
    "possibly rotational, be careful", not as certainty."""
    if platform.system() != "Linux":
        return None
    try:
        st = os.stat(path)
        dev_link = f"/sys/dev/block/{os.major(st.st_dev)}:{os.minor(st.st_dev)}"
        if not os.path.exists(dev_link):
            return None
        parts = os.path.realpath(dev_link).split(os.sep)
        if "block" not in parts:
            return None
        # .../block/sda/sda1 (partition) or .../block/sda (whole disk):
        # queue/rotational only exists on the whole disk, right after "block".
        disk_dir = os.sep.join(parts[:parts.index("block") + 2])
        rot_file = os.path.join(disk_dir, "queue", "rotational")
        if os.path.exists(rot_file):
            with open(rot_file) as f:
                return f.read().strip() == "1"
    except Exception:
        pass
    return None


def recommend_concurrency(file_count, avg_size_bytes, rotational):
    """-> (workers, reason). A starting point from file count, average size and
    (Linux, best effort) whether the destination is a spinning disk - never an
    authoritative number. autotune() measures instead of guessing."""
    if file_count <= 1:
        return 1, "Only one file - nothing to parallelize."
    if rotational is True:
        return 2, ("Destination looks like a spinning hard drive - it has to "
                   "physically seek between simultaneous writes, so a high "
                   "number here can be slower, not faster. Kept low on purpose.")
    if avg_size_bytes > 200 * 1024 * 1024:
        return min(3, file_count), (
            "These are large files - a single transfer already saturates most "
            "of the available throughput, so extra parallel transfers help less "
            "than they do for many small files.")
    reason = ("Lots of smaller files - this is the case parallel transfer helps "
              "most with.")
    if rotational is None:
        reason += (" (couldn't determine the destination's disk type, so "
                   "treating it as best-case.)")
    return min(6, file_count), reason


# ── copying ──────────────────────────────────────────────────────────────────
def transfer_one(item, mode, stop_check, log, settle=TRANSFER_SETTLE_SECONDS,
                 max_wait=TRANSFER_MAX_WAIT):
    """Carry out one planned item. -> (status, src, dst, size_or_message); status is
    "done", "same" (an identical one is there), "kept" (left because of a rule),
    "skipped" (still in use after max_wait), "stopped" or "error"."""
    src, dst = item["src"], item["dst"]
    if item["action"] == "error":
        return ("error", src, None, item["why"])
    if item["action"] == "skip":
        if item["why"] == "stopped":
            return ("stopped", src, None, None)
        return ("same" if item["same"] else "kept", src, dst, item["why"])
    if stop_check and stop_check():
        return ("stopped", src, None, None)
    try:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
    except OSError as e:
        return ("error", src, None, str(e))
    if not file_safety.wait_until_ready(src, settle=settle, poll_interval=0.25,
                                        max_wait=max_wait, log=log, stop_check=stop_check):
        if stop_check and stop_check():
            return ("stopped", src, None, None)
        if os.path.exists(src):
            return ("skipped", src, None,
                    f"still in use after {int(max_wait)}s - left where it is")
        return ("error", src, None, "file disappeared while waiting for it")
    replace = item["action"] == "replace"
    try:
        item["size"] = os.path.getsize(src)
        if not replace and os.path.lexists(dst):
            raise FileExistsError(f"{dst} appeared meanwhile; nothing was written over")
        if mode == "move" and file_safety._same_device(src, dst):
            try:
                os.replace(src, dst)            # the data does not move at all
                item["how"] = "renamed"
                return ("done", src, dst, item["size"])
            except OSError as e:
                if e.errno != errno.EXDEV:
                    raise
        item["before"] = file_safety._sig(src)
        item["digest"] = file_safety.safe_copy(src, dst, overwrite=replace, hashed=True,
                                               proven=replace, durable=mode == "move")
        item["how"] = "copied"
        return ("done", src, dst, item["size"])
    except Exception as e:
        return ("error", src, None, str(e))


# ── checking ─────────────────────────────────────────────────────────────────
def check_one(item, mode, rules):
    """After the copying. -> (status, src, dst, size_or_message) replacing the earlier
    one: "done" (checked), "bad" (does not match), "same" or "error"."""
    src, dst = item["src"], item["dst"]
    try:
        if item.get("how") == "renamed":
            if not os.path.isfile(dst) or os.path.getsize(dst) != item["size"]:
                return ("bad", src, dst, "not found where it was moved to")
            return ("done", src, dst, item["size"])
        if item.get("how") == "copied":
            if file_safety.disk_hash(dst) != item["digest"]:
                os.remove(dst)
                return ("bad", src, dst, "the copy did not match and was removed; "
                                         "the original is untouched")
            if mode == "move":
                if file_safety._sig(src) != item["before"]:
                    return ("error", src, dst, "the original changed after it was copied, "
                                               "so it was kept")
                os.remove(src)
            return ("done", src, dst, item["size"])
        # an identical file was already there and the rule says the original may go
        if os.path.samefile(src, dst) or not same_content(src, dst):
            return ("error", src, dst, "no longer identical; the original was kept")
        os.remove(src)
        return ("same", src, dst, "original removed, an identical copy is there")
    except OSError as e:
        return ("error", src, dst, f"could not be checked: {e}")


def run_transfer(pairs, dest_root, mode, concurrency, overwrite=False,
                 stop_check=None, log=None, on_result=None,
                 settle=TRANSFER_SETTLE_SECONDS, max_wait=TRANSFER_MAX_WAIT,
                 rules=None, items=None, progress=None, skip_check=None):
    """Plan, copy with up to `concurrency` files in flight, then check. Returns one
    (status, src, dst, size_or_message) per file; see transfer_one and check_one.
    A file whose check was skipped (skip_check) is "unchecked".

    on_result(...) is called as each file is copied, progress(stage, done, total) for
    the stages "compare" and "check". `overwrite` is short for replacing everything."""
    concurrency, _warning = clamp_workers(concurrency)
    if rules is None:
        rules = Rules("replace", "replace") if overwrite else Rules()
    if items is None:
        items = plan(pairs, dest_root, rules, concurrency, stop_check,
                     progress=progress and (lambda i, n: progress("compare", i, n)))
    results = [None] * len(items)
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {pool.submit(transfer_one, item, mode, stop_check, log, settle,
                               max_wait): i for i, item in enumerate(items)}
        for future in as_completed(futures):
            results[futures[future]] = result = future.result()
            if on_result:
                on_result(*result)

    due = [i for i, (item, result) in enumerate(zip(items, results))
           if result[0] == "done"
           or (mode == "move" and rules.drop_same and result[0] == "same")]

    def check(i):
        if skip_check and skip_check():
            item = items[i]
            return i, ("unchecked", item["src"], item["dst"],
                       "not checked" + ("; the original was kept" if mode == "move"
                                        and item.get("how") != "renamed" else ""))
        return i, check_one(items[i], mode, rules)

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        for n, (i, result) in enumerate(pool.map(check, due), 1):
            results[i] = result
            if progress:
                progress("check", n, len(due))
    return results


# ── auto-tune: measure instead of guess ──────────────────────────────────────
def pick_sample(pairs, max_files=TUNE_MAX_FILES, max_bytes=TUNE_MAX_BYTES):
    """Files spread evenly through the list, small enough to copy quickly.
    -> ([abs_path, ...], total_bytes). A file bigger than a quarter of the
    byte budget is skipped (the test is about many small files)."""
    sized = []
    for abs_path, _rel in pairs:
        try:
            sized.append((abs_path, os.path.getsize(abs_path)))
        except OSError:
            continue
    sized = [(p, s) for p, s in sized if 0 < s <= max_bytes // 4]
    if not sized:
        return [], 0
    stride = max(1, len(sized) // max_files)
    picked, total = [], 0
    for p, s in sized[::stride]:
        if len(picked) >= max_files or total + s > max_bytes:
            break
        picked.append(p)
        total += s
    return picked, total


def pick_knee(results, tolerance=TUNE_TOLERANCE):
    """results: [(workers, seconds)]. The FEWEST workers whose speed is within
    `tolerance` of the fastest - more than that only queues."""
    timed = [(w, 1.0 / max(sec, 1e-9)) for w, sec in results]
    best = max(speed for _w, speed in timed)
    return min(w for w, speed in timed if speed >= best * (1 - tolerance))


def _read_through(paths):
    """Read every sample file once so later runs read from memory, not disk:
    the test is about the destination, and an uncached first run would make
    the low worker counts look unfairly slow."""
    for p in paths:
        with open(p, "rb") as f:
            while f.read(1024 * 1024):
                pass


def _timed_copy(paths, tmp_dir, workers, stop_check):
    for name in os.listdir(tmp_dir):
        os.remove(os.path.join(tmp_dir, name))
    t0 = time.perf_counter()

    def one(item):
        i, p = item
        if stop_check and stop_check():
            return
        file_safety.safe_copy(p, os.path.join(tmp_dir, f"{i}.bin"))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, enumerate(paths)))
    if hasattr(os, "sync"):
        os.sync()                      # count the time to actually reach the disk
    return time.perf_counter() - t0


def autotune(pairs, dest_root, worker_counts=TUNE_WORKERS, stop_check=None,
             progress=None):
    """Copy a sample of the real files into a throwaway folder on the
    destination with 1, 2, 4, 8, 16 workers, and report what is fastest.

    -> None when there is nothing to measure (too few small files) or it was
    stopped; else {"results": [(workers, seconds, MB/s)], "best": workers,
    "sample_files": n, "sample_bytes": b}. `progress(workers, index, total)` is
    called before each run. The throwaway folder is always removed."""
    paths, total_bytes = pick_sample(pairs)
    if len(paths) < TUNE_MIN_FILES:
        return None
    os.makedirs(dest_root, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix=".srboli_tune_", dir=dest_root)
    try:
        _read_through(paths)
        counts = [w for w in worker_counts if w <= len(paths)]
        results = []
        for i, w in enumerate(counts):
            if stop_check and stop_check():
                return None
            if progress:
                progress(w, i, len(counts))
            best = min(_timed_copy(paths, tmp_dir, w, stop_check)
                       for _ in range(TUNE_REPEATS))
            results.append((w, best))
        if stop_check and stop_check():
            return None
        mb = total_bytes / (1024 * 1024)
        return {"results": [(w, sec, mb / max(sec, 1e-9)) for w, sec in results],
                "best": pick_knee(results), "sample_files": len(paths),
                "sample_bytes": total_bytes}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
