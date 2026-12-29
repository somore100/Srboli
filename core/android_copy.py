# core/android_copy.py - Android refuses part of what shutil.copy2 does after the data is
# written (seen on a phone: "Permission denied", errno 13, from copy2, while a plain
# copyfile works). The data matters; the extra file details are best effort.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil


def tolerant_copystat(real):
    def copystat(src, dst, *, follow_symlinks=True):
        try:
            real(src, dst, follow_symlinks=follow_symlinks)
        except PermissionError:
            try:                                    # keep at least the file's date
                st = os.stat(src, follow_symlinks=follow_symlinks)
                os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))
            except (OSError, NotImplementedError):
                pass
    copystat._srboli = True
    return copystat


def install(force=False):
    """On Android (or when forced, for tests): make copy2, copytree and move use it."""
    if (force or "ANDROID_ARGUMENT" in os.environ) and not getattr(shutil.copystat, "_srboli", False):
        shutil.copystat = tolerant_copystat(shutil.copystat)
