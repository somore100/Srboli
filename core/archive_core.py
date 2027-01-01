# core/archive_core.py - look inside, extract and create zip and tar archives. No Kivy.
# An archive from the internet is not trusted: nothing may be written outside the chosen
# folder, links and device files are left out, and nothing is overwritten.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import stat
import tarfile
import time
import zipfile
import zlib

KINDS = {"zip": ".zip", "tar": ".tar", "tar.gz": ".tar.gz", "tar.xz": ".tar.xz"}
LEVELS = ("normal", "smallest", "no compression")
EXTENSIONS = (".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
MOST = 200_000                  # entries: more than this is not a sensible archive
CHUNK = 1024 * 1024
_STRICT_NAMES = os.name == "nt" or "ANDROID_ARGUMENT" in os.environ


class ArchiveError(Exception):
    pass


def is_archive_name(name):
    return (name or "").lower().endswith(EXTENSIONS)


def stem(name):
    """photos.tar.gz -> photos"""
    name = os.path.basename(name)
    for ext in sorted(EXTENSIONS, key=len, reverse=True):
        if name.lower().endswith(ext) and len(name) > len(ext):
            return name[:-len(ext)]
    return os.path.splitext(name)[0] or "archive"


def free_name(folder, name, ext=None):
    """folder/name, or "name (2)" and so on when that is taken."""
    base, ext = (name, ext) if ext is not None else os.path.splitext(name)
    path, n = os.path.join(folder, base + ext), 2
    while os.path.lexists(path):
        path = os.path.join(folder, f"{base} ({n}){ext}")
        n += 1
    return path


def safe_parts(name, strict=_STRICT_NAMES):
    """The folders and file name an entry may be written as, or None if it points
    somewhere it must not (absolute, "..", a drive letter)."""
    name = name.replace("\\", "/")
    if name.startswith("/") or (len(name) > 1 and name[1] == ":"):
        return None
    parts = [p for p in name.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or "\x00" in p for p in parts):
        return None
    if strict:
        parts = ["".join("_" if c in '<>:"|?*' or ord(c) < 32 else c for c in p).rstrip(". ")
                 or "_" for p in parts]
    return parts


def _open(path):
    if not os.path.isfile(path):
        raise ArchiveError("That file is not there.")
    try:
        if zipfile.is_zipfile(path):
            return "zip", zipfile.ZipFile(path)
        if tarfile.is_tarfile(path):
            return "tar", tarfile.open(path)
    except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error) as e:
        raise ArchiveError(f"It cannot be read: {e}")
    raise ArchiveError("This is not a zip or tar archive (RAR and 7z are not supported).")


def _entries(kind, archive):
    out = []
    if kind == "zip":
        for i in archive.infolist():
            note = ""
            if stat.S_ISLNK(i.external_attr >> 16):
                note = "link"
            elif i.flag_bits & 1:
                note = "password"
            out.append({"name": i.filename, "size": i.file_size, "folder": i.is_dir(),
                        "note": note, "info": i})
    else:
        for m in archive:
            note = "" if m.isreg() or m.isdir() else "link" if m.issym() or m.islnk() else "device"
            out.append({"name": m.name, "size": m.size if m.isreg() else 0, "folder": m.isdir(),
                        "note": note, "info": m})
            if len(out) > MOST:
                break
    if len(out) > MOST:
        raise ArchiveError(f"It holds more than {MOST} entries.")
    for e in out:
        if safe_parts(e["name"]) is None:
            e["note"] = "unsafe path"
    return out


def list_entries(path):
    kind, archive = _open(path)
    try:
        with archive:
            return [{k: v for k, v in e.items() if k != "info"} for e in _entries(kind, archive)]
    except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError, zlib.error) as e:
        raise ArchiveError(f"It cannot be read: {e}")


def _inside(root, path):
    return os.path.commonpath([root, os.path.realpath(path)]) == root


def extract(path, into, names=None, password="", progress=None, cancelled=None):
    """Put the archive (or just `names`) into a new folder in `into`, named after it.
    Returns (folder, files written, [(name, why it was left out)])."""
    kind, archive = _open(path)
    written, skipped = 0, []
    try:
        with archive:
            wanted = [e for e in _entries(kind, archive) if names is None or e["name"] in names]
            if not wanted:
                raise ArchiveError("Nothing to extract.")
            need = sum(e["size"] for e in wanted)
            os.makedirs(into, exist_ok=True)
            room = shutil.disk_usage(into).free
            if need > room:
                raise ArchiveError(f"It needs {need / 1e9:.1f} GB and {room / 1e9:.1f} GB is free.")
            folder = free_name(into, stem(path), "")
            os.mkdir(folder)
            root = os.path.realpath(folder)
            for n, e in enumerate(wanted):
                if cancelled and cancelled():
                    break
                if progress:
                    progress(n, len(wanted))
                if e["note"] not in ("", "password"):
                    skipped.append((e["name"], e["note"]))
                    continue
                target = os.path.join(root, *safe_parts(e["name"]))
                try:
                    if e["folder"]:
                        os.makedirs(target, exist_ok=True)
                        continue
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    if not _inside(root, os.path.dirname(target)):
                        skipped.append((e["name"], "unsafe path"))
                        continue
                    if os.path.lexists(target):
                        target = free_name(os.path.dirname(target), os.path.basename(target))
                    if kind == "zip":
                        source = archive.open(e["info"], pwd=password.encode() or None)
                    else:
                        source = archive.extractfile(e["info"])
                    try:
                        with source, open(target, "xb") as out:
                            while True:
                                if cancelled and cancelled():
                                    raise InterruptedError
                                block = source.read(CHUNK)
                                if not block:
                                    break
                                out.write(block)
                    except BaseException:
                        if os.path.lexists(target):
                            os.remove(target)              # never leave half a file
                        raise
                    written += 1
                except InterruptedError:
                    break
                except NotImplementedError:
                    skipped.append((e["name"], "a kind of password or packing Srboli cannot open"))
                except RuntimeError as err:                # zipfile's word for a bad password
                    skipped.append((e["name"], "needs the password" if "password" in str(err).lower()
                                    else str(err)))
                except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError, zlib.error) as err:
                    skipped.append((e["name"], "damaged or wrong password"
                                    if e["note"] == "password" else str(err)))
    except (tarfile.TarError, zipfile.BadZipFile, EOFError, zlib.error) as e:
        raise ArchiveError(f"It cannot be read: {e}")
    except OSError as e:
        raise ArchiveError(str(e))
    return folder, written, skipped


def gather(sources):
    """[(path on disk, name in the archive)] for files and whole folders; links are left out."""
    out, used = [], set()
    for source in sources:
        source = os.path.abspath(source)
        top, n = os.path.basename(source) or "root", 2
        while top.lower() in used:                     # two things with the same name
            base, ext = os.path.splitext(os.path.basename(source))
            top, n = f"{base} ({n}){ext}", n + 1
        used.add(top.lower())
        if os.path.islink(source):
            continue
        if os.path.isfile(source):
            out.append((source, top))
        for folder, dirs, files in os.walk(source):
            dirs.sort()
            rel = os.path.relpath(folder, source)
            here = top if rel == "." else f"{top}/{rel.replace(os.sep, '/')}"
            if not dirs and not files:
                out.append((folder, here))
            for name in sorted(files):
                full = os.path.join(folder, name)
                if os.path.isfile(full) and not os.path.islink(full):
                    out.append((full, f"{here}/{name}"))
    return out


def create(sources, into, name, kind="zip", level="normal", progress=None, cancelled=None):
    """Pack files and folders into a new archive in `into`. Returns (path, files packed),
    or (None, 0) when stopped."""
    if kind not in KINDS:
        raise ArchiveError(f"Unknown kind: {kind}")
    name = "".join(c for c in (name or "").strip() if c not in '<>:"/\\|?*\x00') or "archive"
    if name.lower().endswith(KINDS[kind]):
        name = name[:-len(KINDS[kind])] or "archive"
    items = gather(sources)
    if not items:
        raise ArchiveError("There is nothing to pack.")
    part = None
    try:
        os.makedirs(into, exist_ok=True)
        path = free_name(into, name, KINDS[kind])
        part = path + ".part"
        skip = {os.path.realpath(part), os.path.realpath(path)}
        count = 0
        if kind == "zip":
            method = zipfile.ZIP_STORED if level == "no compression" else zipfile.ZIP_DEFLATED
            archive = zipfile.ZipFile(part, "w", method, strict_timestamps=False,
                                      compresslevel={"smallest": 9, "normal": 6}.get(level))
            add = archive.write
        else:
            mode, options = {"tar": ("w", {}), "tar.gz": ("w:gz", {"compresslevel": 6}),
                             "tar.xz": ("w:xz", {})}[kind]
            if kind == "tar.gz" and level != "normal":
                options = {"compresslevel": 9 if level == "smallest" else 0}
            archive = tarfile.open(part, mode, **options)
            add = lambda src, arc: archive.add(src, arc, recursive=False)
        with archive:
            for n, (source, arc) in enumerate(items):
                if cancelled and cancelled():
                    break
                if progress:
                    progress(n, len(items))
                if os.path.realpath(source) in skip:       # never pack itself
                    continue
                add(source, arc)
                count += os.path.isfile(source)
        if cancelled and cancelled():
            os.remove(part)
            return None, 0
        os.replace(part, path)
    except (OSError, tarfile.TarError, zipfile.LargeZipFile, ValueError) as e:
        if part and os.path.exists(part):
            os.remove(part)
        raise ArchiveError(str(e))
    return path, count


def size_text(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
