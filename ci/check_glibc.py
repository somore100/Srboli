#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""check_glibc.py <build folder> <version>: fail when anything packed into a Linux build
asks for a newer glibc than that. Such a library loads on the build machine and not on
the user's."""
import os
import re
import sys

WANTED = re.compile(rb"GLIBC_(\d+)\.(\d+)")


def needs(path):
    """The newest (major, minor) an ELF file asks for, or None."""
    with open(path, "rb") as f:
        if f.read(4) != b"\x7fELF":
            return None
        found = [(int(a), int(b)) for a, b in WANTED.findall(f.read())]
    return max(found, default=None)


def too_new(folder, limit):
    out = []
    for base, _dirs, names in os.walk(folder):
        for name in names:
            path = os.path.join(base, name)
            if os.path.islink(path):
                continue
            version = needs(path)
            if version and version > limit:
                out.append((os.path.relpath(path, folder), version))
    return sorted(out)


def main(argv):
    folder, limit = argv[0], tuple(int(n) for n in argv[1].split("."))
    if not os.path.isdir(folder):
        print(f"no such folder: {folder}")
        return 2
    bad = too_new(folder, limit)
    for name, (major, minor) in bad:
        print(f"{name} needs GLIBC_{major}.{minor}")
    print(f"{len(bad)} file(s) need more than GLIBC_{argv[1]}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
