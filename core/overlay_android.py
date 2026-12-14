# core/overlay_android.py - the app's side of the floating button
# (java/org/somore100/srboli/OverlayService.java).
import os


def supported():
    return "ANDROID_ARGUMENT" in os.environ


def _service():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.OverlayService")


def is_on():
    """True once the user has switched the accessibility service on."""
    return bool(supported() and _service().isOn())


def show():
    _service().show()


def hide():
    _service().hide()


SERVICE = "org.somore100.srboli.OverlayService"


def _open(action, package_uri=False, highlight=False):
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    intent = Intent(action)
    if package_uri:
        Uri = autoclass("android.net.Uri")
        intent.setData(Uri.parse("package:" + activity.getPackageName()))
    if highlight:
        # many phones then scroll to our entry and mark it; others ignore this
        Bundle = autoclass("android.os.Bundle")
        key, name = ":settings:fragment_args_key", activity.getPackageName() + "/" + SERVICE
        args = Bundle()
        args.putString(key, name)
        intent.putExtra(key, name)
        intent.putExtra(":settings:show_fragment_args", args)
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    activity.startActivity(intent)


def open_accessibility_settings():
    _open("android.settings.ACCESSIBILITY_SETTINGS", highlight=True)


def open_app_info():
    """Where "Allow restricted settings" hides, under the three dots."""
    _open("android.settings.APPLICATION_DETAILS_SETTINGS", package_uri=True)
