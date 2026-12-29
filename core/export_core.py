# core/export_core.py - copy logs or data into one zip in a folder the user can
# reach (on a phone: the Download folder), because the app's own folders are
# private to the app there. Standard library only; never changes the source.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import time
import zipfile


def export_dir():
    """Where exports go: Download on a phone, Downloads/home on a computer."""
    from core.android_storage import shared_storage_root
    root = shared_storage_root()
    for name in ("Download", "Downloads"):
        p = os.path.join(root, name)
        if os.path.isdir(p):
            return p
    return root


# Left out of every export: they hold secrets, and the zip is meant to be shared (F-14).
SECRET_FILES = ("config/ai.json", "daemon/authkey", "config/clipboard_history.json")


def _is_secret(path, root):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    return rel in SECRET_FILES or os.path.basename(path) == "authkey"


class NothingToExport(OSError):
    pass


def zip_folders(folders, dest_dir, prefix, extra_files=()):
    """Zip every file under `folders` (a list) into dest_dir/<prefix>_<time>.zip.
    Returns (zip_path, file_count). Raises OSError if nothing can be written or
    there is nothing to export."""
    files = []
    for f in folders:
        for base, _d, names in os.walk(f):
            for n in names:
                p = os.path.join(base, n)
                if not _is_secret(p, f):
                    files.append((p, f))
    for path in extra_files:
        if os.path.isfile(path):
            files.append((path, os.path.dirname(path)))
    if not files:
        raise NothingToExport("There is nothing to export yet.")
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}.zip")
    seen = set()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path, root in files:
            arc = os.path.join(os.path.basename(root), os.path.relpath(path, root))
            if arc in seen:
                continue
            seen.add(arc)
            try:
                z.write(path, arc)
            except OSError:
                pass
    return out, len(seen)
