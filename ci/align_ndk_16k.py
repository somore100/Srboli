#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Make every library the Android build links 16 KB aligned.

NDK r25b linked for 4 KB memory pages (r28 aligns by itself; this stays as a safety). Newer phones can use 16 KB pages, and
Android warns about (or cannot load) libraries that are not aligned for them.
The build compiles many libraries in different ways (make, ndk-build, CMake,
setup.py), but all of them link through the NDK's linker, so the linker is
replaced by a small wrapper that adds the flag.

Usage: align_ndk_16k.py NDK_FOLDER
"""
import os
import sys

WRAPPER = """#!/bin/sh
# Added by ci/align_ndk_16k.py
# last wins: clang passes its own max-page-size=4096 for Android, so ours goes after
exec "$(dirname "$0")/lld" -flavor gnu "$@" -z max-page-size=16384
"""


def patch(ndk):
    folder = os.path.join(ndk, "toolchains", "llvm", "prebuilt",
                          "linux-x86_64", "bin")
    if not os.path.exists(os.path.join(folder, "lld")):
        raise SystemExit("no linker found in " + folder)
    for name in ("ld.lld", "ld"):
        path = os.path.join(folder, name)
        if os.path.lexists(path):
            os.remove(path)          # a link to lld: never write through it
        with open(path, "w") as out:
            out.write(WRAPPER)
        os.chmod(path, 0o755)
        print("wrapped", path)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    patch(sys.argv[1])
