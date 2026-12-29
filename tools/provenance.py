#!/usr/bin/env python3
# tools/provenance.py - the two ownership lines in every code file: who wrote it, under
# which licence, and where it came from. "--check" lists files without them (the tests
# run it), "--write" adds them.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWNER = ("SPDX-FileCopyrightText: 2026-2027 somore100 "
         "<https://github.com/somore100/Srboli>")
# Commons Clause has no SPDX id of its own, hence LicenseRef-. The text is license.txt.
LICENCE = "SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause"
MARKS = {".py": "#", ".sh": "#", ".yml": "#", ".spec": "#", ".java": "//", ".gs": "//"}
MARKED = re.compile(r"^(#|//) SPDX-FileCopyrightText:", re.M)
NOT_OURS = ("Srboli-Android-APK/",)          # someone else's download, never touched


def code_files(root=ROOT):
    out = subprocess.run(["git", "-C", root, "ls-files", "-co", "--exclude-standard"],
                         capture_output=True, text=True, check=True).stdout.splitlines()
    return sorted(p for p in out
                  if os.path.splitext(p)[1] in MARKS and ".sync-conflict-" not in p
                  and not p.startswith(NOT_OURS) and os.path.isfile(os.path.join(root, p)))


def marked(text):
    return bool(MARKED.search(text))


def add(text, mark):
    """The lines go under the comment a file opens with, so a shebang stays first."""
    lines = text.split("\n")
    at = 0
    while at < len(lines) and lines[at].startswith(mark):
        at += 1
    lines[at:at] = [f"{mark} {OWNER}", f"{mark} {LICENCE}"]
    return "\n".join(lines)


def missing(root=ROOT):
    out = []
    for path in code_files(root):
        with open(os.path.join(root, path), encoding="utf-8", newline="") as f:
            if not marked(f.read()):
                out.append(path)
    return out


def write(root=ROOT):
    paths = missing(root)
    for path in paths:
        full = os.path.join(root, path)
        with open(full, encoding="utf-8", newline="") as f:
            text = f.read()
        eol = "\r\n" if "\r\n" in text else "\n"
        new = add(text.replace("\r\n", "\n"), MARKS[os.path.splitext(path)[1]])
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(new.replace("\n", eol))
    return paths


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        print(f"headers added to {len(write())} files")
    elif sys.argv[1:] == ["--check"]:
        bare = missing()
        print("\n".join(bare) or "every code file has its header")
        sys.exit(1 if bare else 0)
    else:
        sys.exit("usage: python3 tools/provenance.py --check | --write")
