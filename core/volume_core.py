# core/volume_core.py - share many files past an upload limit: pack them into
# volumes no bigger than the limit (folders or zips), cutting files that are
# bigger than one volume into parts, and put everything back together.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import fnmatch
import hashlib
import json
import os
import shutil
import uuid
import zipfile

MANIFEST = "srboli-volumes.json"
PACKINGS = [("folder", "Folders"), ("store", "Zip, no compression"),
            ("normal", "Zip, normal compression"), ("best", "Zip, smallest (LZMA)")]
_ZIP = {"store": zipfile.ZIP_STORED, "normal": zipfile.ZIP_DEFLATED,
        "best": zipfile.ZIP_LZMA}
MIN_LIMIT = 64 * 1024
MAX_VOLUMES = 999
BLOCK = 1 << 20


class VolumeError(Exception):
    pass


def files_in(paths):
    """The files named, and those inside the folders named. No links."""
    out = []
    for path in paths:
        if os.path.isdir(path):
            for folder, dirs, names in os.walk(path):
                dirs.sort()
                out += [os.path.join(folder, n) for n in sorted(names)]
        else:
            out.append(path)
    seen, result = set(), []
    for p in out:
        real = os.path.realpath(p)
        if real not in seen and os.path.isfile(p) and not os.path.islink(p):
            seen.add(real)
            result.append(p)
    return result


def _unique_names(paths):
    """A flat, unrepeated name for each file (case does not tell apart)."""
    used, out = {MANIFEST.lower()}, []
    for path in paths:
        base, ext = os.path.splitext(os.path.basename(path))
        name, n = base + ext, 2
        while name.lower() in used:
            name, n = f"{base} ({n}){ext}", n + 1
        used.add(name.lower())
        out.append(name)
    return out


def _cost(size, name):
    """The most a file (or part) can take up in a zip: data that will not
    compress grows a little, and each entry has headers."""
    return size + size // 100 + 512 + 2 * len(name.encode())


def clean_name(name):
    """A safe start for the volume names ('volume' when nothing usable is left)."""
    name = "".join(c for c in str(name or "") if c not in '<>:"/\\|?*' and ord(c) >= 32)
    return name.strip(" .")[:60] or "volume"


def without(paths, patterns):
    """Leave out files whose name matches one of "*.tmp, Thumbs.db" (any case)."""
    wanted = [p.strip().lower() for p in str(patterns or "").split(",") if p.strip()]
    return [p for p in paths
            if not any(fnmatch.fnmatchcase(os.path.basename(p).lower(), w) for w in wanted)]


def make_plan(paths, limit=None, count=None, max_files=None, keep_whole=False, exclude=""):
    """{"files": [...], "volumes": [[piece, ...], ...]}. Give `limit` (bytes per
    volume) or `count` (number of volumes, files kept whole). `max_files` also caps how
    many files (or parts of files) one volume holds: "20 files, under 20 MB each"."""
    if max_files is not None and not 1 <= int(max_files) <= 100000:
        raise VolumeError("Files per volume must be a whole number, 1 or more.")
    max_files = int(max_files) if max_files else None
    paths = without(files_in(paths), exclude)
    if not paths:
        raise VolumeError("Pick at least one file.")
    files = [{"name": n, "path": p, "size": os.path.getsize(p), "parts": 1}
             for p, n in zip(paths, _unique_names(paths))]
    by_size = sorted(files, key=lambda f: -f["size"])

    if count:
        if not 1 <= count <= MAX_VOLUMES:
            raise VolumeError(f"Give a number of volumes from 1 to {MAX_VOLUMES}.")
        volumes = [[] for _ in range(min(count, len(files)))]
        loads = [0] * len(volumes)
        for f in by_size:                       # largest into the emptiest
            i = loads.index(min(loads))
            volumes[i].append({"file": f, "part": 0, "offset": 0, "length": f["size"]})
            loads[i] += f["size"]
        if max_files and any(len(v) > max_files for v in volumes):
            raise VolumeError(f"That puts more than {max_files} files in one volume; "
                              "ask for more volumes.")
        return {"files": files, "volumes": volumes}

    if not limit or limit < MIN_LIMIT:
        raise VolumeError("A volume must be at least 64 KB.")
    # every volume carries the list of all files
    room = limit - 1024 - sum(220 + 2 * len(f["name"].encode()) for f in files)
    if room < limit // 2:
        raise VolumeError("The limit is too small for this many files.")
    volumes, loads, pieces = [], [], []
    for f in by_size:
        if _cost(f["size"], f["name"]) <= room:
            pieces.append({"file": f, "part": 0, "offset": 0, "length": f["size"]})
            continue
        if keep_whole:
            raise VolumeError(f"{f['name']} is bigger than one volume. Raise the limit, or "
                              "allow files to be cut into parts.")
        step = (room - _cost(0, f["name"] + ".part0000")) * 100 // 101
        f["parts"] = -(-f["size"] // step)
        if f["parts"] > MAX_VOLUMES:
            raise VolumeError(f"{f['name']} would need too many parts; raise the limit.")
        pieces += [{"file": f, "part": k + 1, "offset": k * step,
                    "length": min(step, f["size"] - k * step)}
                   for k in range(f["parts"])]
    for piece in sorted(pieces, key=lambda p: -p["length"]):
        cost = _cost(piece["length"], piece_name(piece))
        for i, load in enumerate(loads):        # first volume with room
            if load + cost <= room and (not max_files or len(volumes[i]) < max_files):
                volumes[i].append(piece)
                loads[i] += cost
                break
        else:
            volumes.append([piece])
            loads.append(cost)
    if len(volumes) > MAX_VOLUMES:
        raise VolumeError("That would make too many volumes; raise the limit.")
    return {"files": files, "volumes": volumes}


def piece_name(piece):
    name = piece["file"]["name"]
    if not piece["part"]:
        return name
    return f"{name}.part{piece['part']:03d}of{piece['file']['parts']:03d}"


def _blocks(path, offset, length, cancelled):
    with open(path, "rb") as f:
        f.seek(offset)
        while length:
            if cancelled():
                raise VolumeError("Cancelled.")
            data = f.read(min(BLOCK, length))
            if not data:
                raise VolumeError(f"{os.path.basename(path)} changed while reading it.")
            length -= len(data)
            yield data


def _new_folder(parent, name):
    path, n = os.path.join(parent, name), 2
    while os.path.exists(path):
        path, n = os.path.join(parent, f"{name} ({n})"), n + 1
    os.makedirs(path)
    return path


def write(plan, out_parent, packing="normal", limit=None, progress=None,
          cancelled=lambda: False, name="volume"):
    """Write the volumes into a new folder inside `out_parent` and return it.
    progress(done, total) counts volumes; `name` starts the folder and volume names."""
    if packing not in dict(PACKINGS):
        raise VolumeError("Unknown packing.")
    out = None
    try:
        manifest = {"set": uuid.uuid4().hex, "volumes": len(plan["volumes"]), "files": []}
        for f in plan["files"]:
            digest = hashlib.sha256()
            for data in _blocks(f["path"], 0, f["size"], cancelled):
                digest.update(data)
            manifest["files"].append({"name": f["name"], "size": f["size"],
                                      "parts": f["parts"], "sha256": digest.hexdigest()})
        text = json.dumps(manifest, indent=1)
        stem = clean_name(name)
        out = _new_folder(out_parent, stem + "s")
        for number, volume in enumerate(plan["volumes"], 1):
            name = f"{stem} {number:03d} of {len(plan['volumes']):03d}"
            if packing == "folder":
                folder = os.path.join(out, name)
                os.makedirs(folder)
                for piece in volume:
                    with open(os.path.join(folder, piece_name(piece)), "xb") as dst:
                        for data in _blocks(piece["file"]["path"], piece["offset"],
                                            piece["length"], cancelled):
                            dst.write(data)
                with open(os.path.join(folder, MANIFEST), "w", encoding="utf-8") as dst:
                    dst.write(text)
            else:
                target = os.path.join(out, name + ".zip")
                with zipfile.ZipFile(target, "x", _ZIP[packing], strict_timestamps=False) as z:
                    for piece in volume:
                        with z.open(piece_name(piece), "w", force_zip64=piece["length"] >= 1 << 31) as dst:
                            for data in _blocks(piece["file"]["path"], piece["offset"],
                                                piece["length"], cancelled):
                                dst.write(data)
                    z.writestr(MANIFEST, text)
                if limit and os.path.getsize(target) > limit:
                    raise VolumeError(f"{name} came out over the limit.")
            if progress:
                progress(number, len(plan["volumes"]))
        return out
    except BaseException as e:
        if out:                                 # no half set left behind
            shutil.rmtree(out, ignore_errors=True)
        if isinstance(e, OSError):
            raise VolumeError(f"Couldn't write the volumes: {e}")
        raise


def _sources(folder):
    """{entry name: opener} and the manifest, from the volumes in `folder`."""
    entries, manifests, archives = {}, [], []

    def on_disk(path):
        return lambda: open(path, "rb")

    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if name.lower().endswith(".zip") and zipfile.is_zipfile(path):
            z = zipfile.ZipFile(path)
            archives.append(z)
            for entry in z.namelist():
                if entry == MANIFEST:
                    manifests.append(json.loads(z.read(entry)))
                else:
                    entries[entry] = lambda z=z, entry=entry: z.open(entry)
        elif os.path.isdir(path) and os.path.isfile(os.path.join(path, MANIFEST)):
            for entry in os.listdir(path):
                if entry == MANIFEST:
                    with open(os.path.join(path, entry), encoding="utf-8") as f:
                        manifests.append(json.load(f))
                else:
                    entries[entry] = on_disk(os.path.join(path, entry))
    if not manifests:
        raise VolumeError("No Srboli volumes in that folder.")
    if len({m.get("set") for m in manifests}) > 1:
        raise VolumeError("The folder holds volumes of different sets. Keep one set per folder.")
    return entries, manifests[0], archives


def join(folder, out_parent, progress=None, cancelled=lambda: False):
    """Rebuild the original files from the volumes in `folder` into a new
    folder. Returns (that folder, number of files)."""
    out, archives = None, []
    try:
        entries, manifest, archives = _sources(folder)
        wanted = []
        for f in manifest["files"]:
            name = f["name"]
            # the list comes from someone else: a plain file name, nothing more
            if name != os.path.basename(name.replace("\\", "/")) or name in ("", ".", ".."):
                raise VolumeError("The volume list has an unsafe file name.")
            parts = int(f["parts"])
            pieces = [name] if parts == 1 else \
                [f"{name}.part{k:03d}of{parts:03d}" for k in range(1, parts + 1)]
            missing = [p for p in pieces if p not in entries]
            if missing:
                raise VolumeError(f"A volume is missing: {missing[0]} is not here. "
                                  f"Put all {manifest['volumes']} volumes in one folder.")
            wanted.append((f, pieces))
        out = _new_folder(out_parent, "joined")
        for number, (f, pieces) in enumerate(wanted, 1):
            digest, size = hashlib.sha256(), 0
            with open(os.path.join(out, f["name"]), "xb") as dst:
                for piece in pieces:
                    with entries[piece]() as src:
                        while True:
                            if cancelled():
                                raise VolumeError("Cancelled.")
                            data = src.read(BLOCK)
                            if not data:
                                break
                            size += len(data)
                            if size > f["size"]:
                                raise VolumeError(f"{f['name']} is damaged.")
                            digest.update(data)
                            dst.write(data)
            if size != f["size"] or digest.hexdigest() != f["sha256"]:
                raise VolumeError(f"{f['name']} is damaged: it differs from the original.")
            if progress:
                progress(number, len(wanted))
        return out, len(wanted)
    except BaseException as e:
        if out:
            shutil.rmtree(out, ignore_errors=True)
        if isinstance(e, (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile)):
            raise VolumeError(f"Couldn't join the volumes: {e}")
        raise
    finally:
        for z in archives:
            z.close()
