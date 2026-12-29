# The build check for too-new system libraries. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "ci"))
import check_glibc                                            # noqa: E402

folder = tempfile.mkdtemp()
for name, data in (("old.so", b"\x7fELF..GLIBC_2.2.5..GLIBC_2.34"),
                   ("new.so", b"\x7fELF..GLIBC_2.4..GLIBC_2.43"),
                   ("notes.txt", b"GLIBC_2.99")):
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
assert check_glibc.too_new(folder, (2, 35)) == [("new.so", (2, 43))]
assert check_glibc.main([folder, "2.43"]) == 0 and check_glibc.main([folder, "2.35"]) == 1
assert check_glibc.main([folder + "/nothing", "2.35"]) == 2
print("glibc check: OK")
