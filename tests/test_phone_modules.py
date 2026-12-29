# The Android build's Python has no lzma (and may lack bz2 or sqlite3). Every tool must
# still load: File Inspector once didn't, because of one import at the top of a file.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import importlib
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
for name in ("lzma", "_lzma", "bz2", "_bz2", "sqlite3", "_sqlite3"):
    sys.modules[name] = None                    # importing it now raises ImportError

from core import integrity                                    # noqa: E402

folder = tempfile.mkdtemp()
for name, data in (("a.xz", b"\xfd7zXZ\x00" + b"x" * 40), ("a.tar.bz2", b"BZh9" + b"x" * 40),
                   ("a.db", b"SQLite format 3\x00" + b"x" * 100)):
    path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(data)
    state, said = integrity.check(path)
    assert state == integrity.UNKNOWN, (name, state, said)     # not called damaged

if os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"):
    import core.pathbar
    core.pathbar.install()
    from screens.registry import SCREENS
    broken = []
    for route, module, _cls in SCREENS:
        try:
            importlib.import_module(module)
        except ImportError as e:
            broken.append(f"{route}: {e}")
    assert not broken, broken
print("phone modules: OK")
