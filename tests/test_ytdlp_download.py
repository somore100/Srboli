# tests/test_ytdlp_download.py - getting yt-dlp, from a local stand-in release.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import hashlib
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app_data
app_data._APP_DIR = tempfile.mkdtemp()

from core import video_dl_core as core

assert core.asset_for("Linux", "x86_64") == "yt-dlp_linux"
assert core.asset_for("Linux", "mips") is None

with tempfile.TemporaryDirectory() as tmp:
    program = Path(tmp, "yt-dlp_linux")
    program.write_bytes(b"#!/bin/sh\necho stand-in\n")
    good = hashlib.sha256(program.read_bytes()).hexdigest()
    base = Path(tmp).as_uri() + "/"
    for sums in ("0" * 64 + "  yt-dlp_linux\n", "abc  other\n"):
        Path(tmp, "SHA2-256SUMS").write_text(sums)
        try:
            core.install_program(base=base, asset="yt-dlp_linux")
            raise AssertionError("accepted " + sums)
        except RuntimeError:
            pass
        assert os.listdir(os.path.dirname(core.own_program())) == []
    Path(tmp, "SHA2-256SUMS").write_text(f"{good}  yt-dlp_linux\n")
    path = core.install_program(base=base, asset="yt-dlp_linux")
    assert path == core.program_path() == core.own_program() and os.access(path, os.X_OK)

    if os.environ.get("DISPLAY"):
        from kivy.clock import Clock
        from screens.video_dl_screen import VideoDlScreen

        core.module_version = lambda: ""
        os.remove(path)
        core.shutil.which = lambda name: None
        scr = VideoDlScreen()
        assert scr.get_btn.text == "Download yt-dlp" and scr.go_btn.disabled
        real = core.install_program
        core.install_program = lambda p, c: real(p, c, base, "yt-dlp_linux")
        scr.get_program()
        scr.program_thread.join(20)
        Clock.tick()
        assert scr.available and scr.get_btn.text.startswith("Update"), scr.status.text

print("yt-dlp download: OK")
