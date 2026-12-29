# core/file_safety.py - "is it safe to touch this file yet?", and moves/copies
# that can't leave a half-written file behind. Kivy-free; shared by the File
# Sorter (screen + background watcher) and Fast Transfer.
#
# Why size-stability alone isn't enough (the old check): a file that is still
# 0 bytes, a writer that preallocates the final size, one that pauses for a few
# seconds, or a document simply open in an editor all look "finished". So a
# file is READY only when none of these says otherwise:
#   * it is a real file, not empty (an empty file must also be old),
#   * it was last modified / changed at least `settle` seconds ago,
#   * its name doesn't look like an unfinished download (.part, .crdownload...)
#     and it is young,
#   * no editor lock file sits beside it (.~lock.x#, ~$x, .x.swp, .#x),
#   * no other process has it open for writing (Linux: read from /proc;
#     Windows: an exclusive-open test).
# A file untouched for QUIET_SECONDS is accepted immediately; a younger one must
# also stay unchanged over one more poll. So thousands of old files cost one
# stat() each instead of a sleep each.
#
# safe_copy()/safe_move() write to a hidden temporary name in the destination
# folder and rename it into place only after checking the source didn't change
# and the sizes match. A move onto the same disk is a plain atomic rename; across
# disks the original is deleted only after the verified copy is in place.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import errno
import hashlib
import os
import shutil
import stat
import sys
import threading
import time
from collections import namedtuple

SETTLE_SECONDS = 5.0          # untouched this long = probably finished
QUIET_SECONDS = 30.0          # untouched this long = trust it, no second look
EMPTY_FILE_MIN_AGE = 300.0    # a 0-byte file only counts as ready when this old
TEMP_SUFFIXES = (".part", ".partial", ".crdownload", ".download", ".tmp",
                 ".temp", ".!qb", ".aria2", ".opdownload", ".crswap",
                 ".swp", ".swx")

# ready: bool, reason: why not (or "ok"), sig: (size, mtime_ns) or None if gone,
# age: seconds since the last change
Readiness = namedtuple("Readiness", "ready reason sig age")


# ── what else is using the file ──────────────────────────────────────────────
def lock_files_for(path):
    """Editor lock files that exist beside `path`."""
    folder, name = os.path.split(path)
    candidates = [f".~lock.{name}#",          # LibreOffice
                  f"~${name}", f"~${name[2:]}",   # Word / Excel / PowerPoint
                  f".{name}.swp", f".{name}.swx",  # vim
                  f".#{name}"]                # emacs
    return [c for c in candidates if os.path.lexists(os.path.join(folder, c))]


_open_cache = {"at": -1e9, "paths": frozenset()}
_scan_lock = threading.Lock()


def open_for_write_paths(max_age=2.0):
    """Paths some OTHER process has open for writing (Linux only; empty
    elsewhere). One scan of /proc is reused for `max_age` seconds so checking
    thousands of files doesn't scan thousands of times."""
    if not sys.platform.startswith("linux"):
        return frozenset()
    if time.monotonic() - _open_cache["at"] < max_age:
        return _open_cache["paths"]
    # Many worker threads reach this at the same moment (Fast Transfer): only
    # one of them scans, the rest wait and then reuse its result.
    with _scan_lock:
        if time.monotonic() - _open_cache["at"] < max_age:
            return _open_cache["paths"]
        return _scan_open_files()


def _scan_open_files():
    found, me = set(), str(os.getpid())
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit() and p != me]
    except OSError:
        return frozenset()
    for pid in pids:
        fd_dir = f"/proc/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:                       # gone, or another user's
            continue
        for fd in fds:
            try:
                target = os.readlink(f"{fd_dir}/{fd}")
            except OSError:
                continue
            if (not target.startswith("/") or target.endswith(" (deleted)")
                    or target.startswith(("/dev/", "/proc/", "/sys/"))):
                continue
            try:
                with open(f"/proc/{pid}/fdinfo/{fd}") as f:
                    for line in f:
                        if line.startswith("flags:"):
                            if int(line.split()[1], 8) & os.O_ACCMODE != os.O_RDONLY:
                                found.add(target)
                            break
            except (OSError, ValueError):
                continue
    _open_cache["at"], _open_cache["paths"] = time.monotonic(), frozenset(found)
    return _open_cache["paths"]


def _locked_on_windows(path):
    if os.name != "nt":
        return False
    try:
        open(path, "r+b").close()
        return False
    except PermissionError as e:
        return getattr(e, "winerror", None) in (32, 33)   # sharing / lock violation
    except OSError:
        return False


# ── the check ────────────────────────────────────────────────────────────────
def check(path, settle=SETTLE_SECONDS, now=None):
    """One instant look: Readiness(ready, reason, sig, age). Never sleeps."""
    now = time.time() if now is None else now
    try:
        st = os.stat(path)
    except OSError:
        return Readiness(False, "the file is gone", None, 0.0)
    sig = (st.st_size, st.st_mtime_ns)
    if not stat.S_ISREG(st.st_mode):
        return Readiness(False, "not a regular file", sig, 0.0)
    # Every write moves mtime, so "age" is time since the last modification. An
    # mtime in the future (a file copied with preserved timestamps from a clock
    # that runs ahead) is not believable: use ctime for those, so the file
    # doesn't wait until that future date.
    last = st.st_mtime if st.st_mtime <= now + 60 else st.st_ctime
    age = max(0.0, now - last)

    def no(reason):
        return Readiness(False, reason, sig, age)

    if st.st_size == 0 and age < EMPTY_FILE_MIN_AGE:
        return no("it is still empty (0 bytes)")
    if age < settle:
        return no(f"it changed {age:.0f}s ago")
    if os.path.basename(path).lower().endswith(TEMP_SUFFIXES) and age < QUIET_SECONDS:
        return no("it looks like an unfinished download")
    locks = lock_files_for(path)
    if locks:
        return no(f"an editor lock file exists ({locks[0]})")
    if _locked_on_windows(path):
        return no("another program has it open")
    if os.path.realpath(path) in open_for_write_paths():
        return no("another program has it open for writing")
    return Readiness(True, "ok", sig, age)


def is_ready(path, settle=SETTLE_SECONDS):
    return check(path, settle).ready


def wait_until_ready(path, settle=SETTLE_SECONDS, poll_interval=0.5,
                     max_wait=None, log=None, stop_check=None, progress=None):
    """Block (on a background thread - never the UI thread) until the file is
    ready. Returns False if it vanished, `stop_check()` turned true, or
    `max_wait` seconds passed. `progress(waited_seconds, size)` is called each
    poll so a UI can show it is still waiting."""
    last_sig, last_reason, waited = None, None, 0.0
    while True:
        if stop_check and stop_check():
            return False
        r = check(path, settle)
        if r.sig is None:
            return False
        if r.ready and (r.age >= QUIET_SECONDS or r.sig == last_sig):
            return True
        reason = r.reason if not r.ready else "making sure it has stopped changing"
        last_sig = r.sig
        if log and reason != last_reason:
            log(f"  waiting: {reason}")
        last_reason = reason
        if progress:
            progress(waited, r.sig[0])
        if max_wait is not None and waited >= max_wait:
            if log:
                log(f"  gave up waiting ({reason})")
            return False
        time.sleep(poll_interval)
        waited += poll_interval


# ── copy / move that can't leave a half-written file ─────────────────────────
class FileChangedError(OSError):
    """The source changed while it was being copied."""


def _sig(path):
    st = os.stat(path)
    return (st.st_size, st.st_mtime_ns)


def _same_device(src, dst):
    try:
        return os.stat(src).st_dev == os.stat(os.path.dirname(dst) or ".").st_dev
    except OSError:
        return False


def _temp_name(dst):
    folder, name = os.path.split(dst)
    tmp, n = os.path.join(folder, f".{name}.srboli-part"), 0
    while os.path.lexists(tmp):
        n += 1
        tmp = os.path.join(folder, f".{name}.srboli-part{n}")
    return tmp


_CANT_SYNC = {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP}


def _sync(fd):
    try:
        os.fsync(fd)
    except OSError as e:
        if e.errno not in _CANT_SYNC:       # a failing or unplugged drive: say so
            raise


def sync_file(path):
    """A finished file's data, written to the drive and not only held in memory."""
    with open(path, "r+b") as f:            # Windows only syncs a writable handle
        _sync(f.fileno())


def sync_folder(folder):
    """The names in a folder, written to the drive. Windows has no way to ask."""
    if os.name == "nt":
        return
    try:
        fd = os.open(folder or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        _sync(fd)
    finally:
        os.close(fd)


def durable_copy(src, dst):
    """copy2 whose data is on the drive when it returns: the copy_function for a move
    to another disk, which deletes the original next."""
    shutil.copyfile(src, dst)
    sync_file(dst)                          # before the dates: they may make it read-only
    try:
        shutil.copystat(src, dst)
    except OSError:
        pass
    sync_folder(os.path.dirname(dst))
    return dst


def disk_hash(path):
    """SHA-256 of what is on the disk: the file is written out and dropped from memory
    first (where the system allows), so a copy is not just compared with itself in RAM."""
    seen = hashlib.sha256()
    with open(path, "rb") as f:
        try:
            os.fsync(f.fileno())
            if hasattr(os, "posix_fadvise"):
                os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        except OSError:
            pass                        # Windows, or a drive that cannot say
        for block in iter(lambda: f.read(1 << 20), b""):
            seen.update(block)
    return seen.hexdigest()


def _write_copy(src, tmp, seen, durable=False):
    if seen is None:
        shutil.copyfile(src, tmp)
    else:
        with open(src, "rb") as source, open(tmp, "wb") as target:
            for block in iter(lambda: source.read(1 << 20), b""):
                seen.update(block)
                target.write(block)
    if durable:
        sync_file(tmp)
    try:
        shutil.copystat(src, tmp)
    except OSError:
        pass                            # phones and some shares refuse dates: the data counts


def safe_copy(src, dst, overwrite=False, hashed=False, proven=False, durable=False):
    """Copy src to dst; dst appears only once the copy is complete and the
    source is verified unchanged. Raises (and cleans up) otherwise.
    hashed: return the SHA-256 of what was read. proven: also read the copy back and
    compare before it takes dst's place (for replacing a file that is there).
    durable: on the drive before returning (when the original is deleted next)."""
    if not overwrite and os.path.lexists(dst):
        raise FileExistsError(f"{dst} already exists")
    before = _sig(src)
    tmp = _temp_name(dst)
    try:
        seen = hashlib.sha256() if hashed or proven else None
        _write_copy(src, tmp, seen, durable)
        if proven and disk_hash(tmp) != seen.hexdigest():
            raise OSError("the copy does not match the original")
        if _sig(src) != before:
            raise FileChangedError("the file changed while it was being copied")
        if os.path.getsize(tmp) != before[0]:
            raise OSError("the copy is a different size than the original")
        if not overwrite and os.path.lexists(dst):
            raise FileExistsError(f"{dst} already exists")
        os.replace(tmp, dst)
        # seen on a phone: copies reported done and then not there. Check, so a
        # move never deletes the original of a file that did not arrive.
        if not os.path.isfile(dst) or os.path.getsize(dst) != before[0]:
            raise OSError(f"the copy is not there after saving it ({dst})")
        if durable:
            sync_folder(os.path.dirname(dst))
        return seen.hexdigest() if seen is not None else None
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def safe_move(src, dst, overwrite=False):
    """Move src to dst. Same disk: an atomic rename. Another disk: a verified
    safe_copy first, and the original is removed only after that is on the drive."""
    if not overwrite and os.path.lexists(dst):
        raise FileExistsError(f"{dst} already exists")
    if _same_device(src, dst):
        os.replace(src, dst)
        return
    safe_copy(src, dst, overwrite, durable=True)
    try:
        os.remove(src)
    except OSError as e:
        raise OSError(f"copied, but couldn't remove the original: {e}") from e
