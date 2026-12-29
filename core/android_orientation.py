# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Make the app follow the phone's own rotation setting on Android.

Auto-rotate on  -> the app turns with the phone.
Auto-rotate off -> the app stays as the phone is locked.

The build lists several orientations, and depending on the toolchain that can
end up as "fullSensor", which turns the app even when the rotation lock is on.
SCREEN_ORIENTATION_FULL_USER ("as the user set it, all four directions") is
set at run time, so it holds whatever the manifest ended up saying.  No Kivy.
"""
FULL_USER = 13          # ActivityInfo.SCREEN_ORIENTATION_FULL_USER (API 18+)


def follow_phone_rotation(log=None):
    """Returns True if the request was sent. Safe to call anywhere."""
    def _say(msg):
        if log:
            try:
                log(msg)
            except Exception:
                pass
    try:
        from jnius import autoclass
        from android.runnable import run_on_ui_thread
    except Exception as e:                 # not on Android
        _say(f"orientation: not on Android ({e})")
        return False
    try:
        activity = autoclass("org.kivy.android.PythonActivity").mActivity

        @run_on_ui_thread
        def _apply():
            try:
                before = activity.getRequestedOrientation()
                activity.setRequestedOrientation(FULL_USER)
                _say(f"orientation: {before} -> {FULL_USER} (follow phone)")
            except Exception as e2:
                _say(f"orientation: set failed: {e2}")

        _apply()
        return True
    except Exception as e:
        _say(f"orientation: failed: {e}")
        return False
