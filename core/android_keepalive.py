# core/android_keepalive.py - phones: java/.../DownloadService.java keeps Srboli alive
# while a video downloads. Does nothing elsewhere, and never raises.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ


def downloading(on):
    if not ON_ANDROID:
        return
    try:
        from jnius import autoclass
        service = autoclass("org.somore100.srboli.DownloadService")
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        (service.start if on else service.stop)(activity)
    except Exception as e:
        print(f"download service: {e}")
