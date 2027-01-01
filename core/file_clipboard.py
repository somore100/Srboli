# core/file_clipboard.py - put a file itself on the clipboard (computers), so an animated
# GIF pastes into a chat still moving. Phones: java/org/somore100/srboli/GifShare.java.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import pathlib
import shutil
import subprocess
import sys


def copy_file(path):
    """(worked, what to tell the user)"""
    path = os.path.abspath(path)
    done = (True, "Copied. Paste it into the chat.")
    try:
        if sys.platform.startswith("win"):
            quoted = path.replace("'", "''")
            cmd, data = ["powershell", "-NoProfile", "-Command",
                         f"Set-Clipboard -LiteralPath '{quoted}'"], None
        elif sys.platform == "darwin":
            quoted = path.replace("\\", "\\\\").replace('"', '\\"')
            cmd, data = ["osascript", "-e",
                         f'set the clipboard to (POSIX file "{quoted}")'], None
        else:
            data = (pathlib.Path(path).as_uri() + "\r\n").encode()
            if os.environ.get("WAYLAND_DISPLAY") and shutil.which("wl-copy"):
                cmd = ["wl-copy", "--type", "text/uri-list"]
            elif shutil.which("xclip"):
                cmd = ["xclip", "-selection", "clipboard", "-t", "text/uri-list", "-i"]
            else:
                return False, "Install wl-clipboard (Wayland) or xclip (X11) to copy."
        # the Linux tools stay behind to serve the clipboard: don't wait on their output
        subprocess.run(cmd, input=data, check=True, timeout=20,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return done
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"Copy failed: {e}"
