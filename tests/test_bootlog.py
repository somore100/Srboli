# The start-up log: the two runs before are kept, and a run that froze survives any
# number of starts after it. No Kivy window.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
from core import bootlog                                      # noqa: E402

home = tempfile.mkdtemp()
bootlog._candidate_dirs = lambda: [home]


def start(*lines):
    bootlog._path = None                       # as a new run of the app would
    for line in lines:
        bootlog.log(line)


def read(tail=""):
    path = os.path.join(home, f"Srboli_boot{tail}.log")
    with open(path, encoding="utf-8") as f:
        return f.read()


start("first")
assert "first" in read()
start("second", bootlog.STALL_MARK + " 9.0s")
assert not os.path.exists(os.path.join(home, "Srboli_boot.freeze.log"))   # it is the current one
start("third")
assert "third" in read() and "second" in read(".prev") and "first" in read(".prev2")
for name in ("fourth", "fifth", "sixth"):
    start(name)
assert "fifth" in read(".prev") and "fourth" in read(".prev2")
assert "second" in read(".freeze") and bootlog.STALL_MARK in read(".freeze")
print("boot log: OK")
