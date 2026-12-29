# ci/check_licences.py - fail a build that would ship code Srboli's licence can't go with.
#   python ci/check_licences.py dist/Srboli
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import fnmatch
import os
import sys

# file name -> why it must not be there
FORBIDDEN = {
    "*ffpyplayer*": "its FFmpeg is GPL",
    "*x264*": "GPL",
    "*x265*": "GPL",
    "*fdk*aac*": "not redistributable with a GPL FFmpeg",
    "*postproc*": "GPL part of FFmpeg",
    "*libreadline*": "GPL",
    "readline.*.so": "GPL",
    "*libgdbm*": "GPL",
    "*mutagen*": "GPL",
}


def found(folder):
    out = []
    for root, dirs, files in os.walk(folder):
        for name in dirs + files:
            for pattern, why in FORBIDDEN.items():
                if fnmatch.fnmatch(name.lower(), pattern):
                    out.append((os.path.relpath(os.path.join(root, name), folder), why))
                    break
    return out


if __name__ == "__main__":
    bad = found(sys.argv[1])
    for path, why in bad:
        print(f"NOT ALLOWED: {path}  ({why})")
    print("licence check: " + (f"{len(bad)} problem(s)" if bad else "OK"))
    sys.exit(1 if bad else 0)
