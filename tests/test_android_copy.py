# tests/test_android_copy.py - copying still works where the phone refuses the file details
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import errno, os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import android_copy, file_safety

def refuse(src, dst, *, follow_symlinks=True):
    raise PermissionError(errno.EACCES, "Permission denied")

d = tempfile.mkdtemp()
src = os.path.join(d, "a.txt")
with open(src, "w") as f:
    f.write("hello")
os.utime(src, (1000, 1000))
real = shutil.copystat
shutil.copystat = refuse
try:
    try:
        shutil.copy2(src, os.path.join(d, "plain"))
        raise SystemExit("the fake refusal did not happen")
    except PermissionError:
        pass
    android_copy.install(force=True)
    android_copy.install(force=True)                                   # twice is harmless
    dst = os.path.join(d, "b.txt")
    file_safety.safe_copy(src, dst)
    assert open(dst).read() == "hello" and int(os.path.getmtime(dst)) == 1000
    os.makedirs(os.path.join(d, "tree"))
    shutil.copy(src, os.path.join(d, "tree", "c.txt"))
    shutil.copytree(os.path.join(d, "tree"), os.path.join(d, "tree2"))   # folders too
    assert open(os.path.join(d, "tree2", "c.txt")).read() == "hello"
finally:
    shutil.copystat = real
print("android copy OK")
