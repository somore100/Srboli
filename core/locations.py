# core/locations.py - phones and network folders on a Linux desktop. The file manager shows
# them as addresses (mtp://..., smb://..., sftp://...); the desktop (GVFS) also offers each
# one as an ordinary folder, which is what Srboli opens. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import re
import shutil
import subprocess
import sys
from urllib.parse import unquote

ADDRESS = re.compile(r"^([a-z][a-z0-9+.-]*)://", re.I)
NAMES = {"mtp": "Phone", "gphoto2": "Camera", "afc": "iPhone", "smb-share": "Share",
         "sftp": "Server", "ftp": "Server", "dav": "Web folder", "nfs": "Share"}


def gvfs_root():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or (
        f"/run/user/{os.getuid()}" if hasattr(os, "getuid") else "")
    return os.path.join(runtime, "gvfs") if runtime else ""


def is_remote(path):
    """Somewhere reading a file means fetching all of it: no pictures or previews there."""
    root = gvfs_root()
    return bool(root) and os.path.abspath(path).startswith(root + os.sep)


def _gio(*args):
    if not shutil.which("gio"):
        return ""
    try:
        done = subprocess.run(["gio", *args], capture_output=True, timeout=15,
                              env=dict(os.environ, LC_ALL="C.UTF-8"))
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def _field(text, name):
    for line in text.splitlines():
        if line.startswith(name + ":"):
            return line.partition(":")[2].strip()
    return ""


def resolve(text, ask=_gio):
    """An address -> the folder or file it is here. Anything that isn't an address is
    returned as it was. None: an address that can't be opened right now."""
    text = (text or "").strip().strip("\"'")
    match = ADDRESS.match(text)
    if not match:
        return text
    scheme = match.group(1).lower()
    if scheme == "file":
        return unquote(text[len(match.group(0)):]) or None
    local = _field(ask("info", text), "local path")
    if local:
        return local
    if scheme == "mtp":                                  # without gio: the usual place
        host, _, rest = text[len(match.group(0)):].partition("/")
        guess = os.path.join(gvfs_root(), f"mtp:host={host}", *unquote(rest).split("/"))
        if os.path.exists(guess):
            return guess
    return None


def why_not(address):
    return (f"Can't open {address.split('://')[0]}:// here. Connect it (on a phone allow "
            "\"File transfer\") and open it once in your file manager.")


def devices(ask=_gio, root=None):
    """[(name, folder)] of the phones and network folders connected right now."""
    root = gvfs_root() if root is None else root
    if not root or not sys.platform.startswith("linux"):
        return []
    try:
        entries = sorted(os.listdir(root))
    except OSError:
        return []
    out = []
    for entry in entries:
        path = os.path.join(root, entry)
        kind = entry.split(":", 1)[0]
        name = _field(ask("info", path), "display name")
        if not name or name == entry:
            name = NAMES.get(kind, "Device")
        out.append((name, path))
    return out
