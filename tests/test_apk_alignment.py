# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""The APK alignment check: it must flag 4 KB libraries and pass 16 KB ones."""
import os
import struct
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ci"))

import check_16k  # noqa: E402


def elf(align, bits=2):
    head = bytearray(64)
    head[:5] = b"\x7fELF" + bytes([bits])
    struct.pack_into("<Q", head, 32, 64)
    struct.pack_into("<HH", head, 54, 56, 1)
    load = bytearray(56)
    struct.pack_into("<I", load, 0, 1)
    struct.pack_into("<Q", load, 48, align)
    return bytes(head + load)


def apk(folder, files):
    path = os.path.join(folder, "t.apk")
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


with tempfile.TemporaryDirectory() as d:
    seen, bad = check_16k.check(apk(d, {
        "lib/arm64-v8a/libold.so": elf(4096),
        "lib/arm64-v8a/libnew.so": elf(16384),
        "lib/arm64-v8a/libpybundle.so": b"\x1f\x8b not a library",
        "lib/armeabi-v7a/lib32.so": elf(4096, bits=1),
    }))
    assert seen == 2, seen
    assert bad == [("lib/arm64-v8a/libold.so", 4096)], bad
print("OK  APK alignment check")
