#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Fail if a 64-bit library in an APK is not 16 KB aligned.

Usage: check_16k.py APP.apk
libpybundle.so is a packed archive with a .so name, so anything that is not
an ELF file is skipped. 32-bit libraries never run with 16 KB pages.
"""
import io
import struct
import sys
import zipfile

PAGE = 16384
PT_LOAD = 1


def smallest_alignment(data):
    """Smallest LOAD alignment of a 64-bit ELF file, or None for anything else."""
    if data[:4] != b"\x7fELF" or data[4] != 2:
        return None
    (table,) = struct.unpack_from("<Q", data, 32)
    size, count = struct.unpack_from("<HH", data, 54)
    found = []
    for i in range(count):
        at = table + i * size
        if struct.unpack_from("<I", data, at)[0] == PT_LOAD:
            found.append(struct.unpack_from("<Q", data, at + 48)[0])
    return min(found) if found else None


def check(apk):
    """(libraries looked at, [(name, alignment) of the bad ones])."""
    seen, bad = 0, []
    with zipfile.ZipFile(apk) as z:
        for name in z.namelist():
            if not (name.startswith("lib/") and name.endswith(".so")):
                continue
            align = smallest_alignment(z.read(name))
            if align is None:
                continue
            seen += 1
            if align < PAGE:
                bad.append((name, align))
    return seen, bad


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    seen, bad = check(sys.argv[1])
    for name, align in bad:
        print("NOT 16 KB aligned: %s (%d)" % (name, align))
    print("%d 64-bit libraries checked, %d not aligned" % (seen, len(bad)))
    sys.exit(1 if bad or not seen else 0)
