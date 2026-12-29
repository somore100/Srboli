# The Windows build compiles with Python 3.10 and some systems still run 3.11: every file must
# be valid there too, not only on the newer Python the tests run on.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# compile() in memory: nothing is written next to the files
CODE = """
import sys
bad = []
for path in sys.stdin.read().splitlines():
    try:
        compile(open(path, "rb").read(), path, "exec")
    except SyntaxError as e:
        bad.append(f"{path}:{e.lineno}: {e.msg}")
print("\\n".join(bad))
"""
SKIP = {".git", ".venv", "venv", ".buildozer", "build", "dist", "bin", "__pycache__",
        "srboli_data", "Srboli-Android-APK"}

files = []
for base, dirs, names in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in SKIP]
    files += [os.path.join(base, n) for n in names
              if n.endswith(".py") and "sync-conflict" not in n]

checked = []
for version in ("3.10", "3.11"):
    python = shutil.which("python" + version)
    if not python and "%d.%d" % sys.version_info[:2] == version:
        python = sys.executable
    if not python:
        continue
    done = subprocess.run([python, "-c", CODE], input="\n".join(files), capture_output=True, text=True)
    assert done.returncode == 0 and not done.stdout.strip(), f"Python {version}:\n{done.stdout}{done.stderr}"
    checked.append(version)
print("old Python syntax: " + (f"OK on {', '.join(checked)} ({len(files)} files)" if checked
                               else "skipped (no 3.10 or 3.11 here)"))
