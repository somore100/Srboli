# core/overlay_android.py - the app's side of the floating button
# (java/org/somore100/srboli/FloatingButton.java).
import os


def supported():
    return "ANDROID_ARGUMENT" in os.environ


def _button():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.FloatingButton")


def _activity():
    from jnius import autoclass
    return autoclass("org.kivy.android.PythonActivity").mActivity


def is_on():
    """True once the user has allowed "Display over other apps"."""
    return bool(supported() and _button().allowed(_activity()))


def is_shown():
    return bool(supported() and _button().shown())


def show():
    _button().show(_activity())


def hide():
    _button().hide()


def _open(action):
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    activity = _activity()
    intent = Intent(action)
    intent.setData(Uri.parse("package:" + activity.getPackageName()))
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    activity.startActivity(intent)


def open_overlay_settings():
    _open("android.settings.action.MANAGE_OVERLAY_PERMISSION")


def open_app_info():
    """Where "Allow restricted settings" hides, under the three dots."""
    _open("android.settings.APPLICATION_DETAILS_SETTINGS")
