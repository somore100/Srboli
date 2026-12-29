# Make buildozer skip preview build-tools (e.g. 38.0.0rc1) when it picks the newest one.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import buildozer.targets.android as a

path = a.__file__
text = open(path).read()
old = "            version = package_name.split(';')[1]\n"
new = old + ("            if any(x in version for x in ('rc', 'alpha', 'beta')):\n"
             "                continue\n")
if "('rc', 'alpha', 'beta')" not in text:
    assert old in text, "buildozer changed: patch needs updating"
    open(path, "w").write(text.replace(old, new, 1))
print("patched", path)
