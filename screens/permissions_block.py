# screens/permissions_block.py - Settings > Permissions.
# Android: what Srboli may do on the phone, which tools use it, and a button for
# each. Windows and macOS: buttons that open the system's privacy pages.
# Nothing is requested at install; tools also ask in context.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import platform

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

from core import android_storage as store
from core import permissions

GOOD = (0.4, 0.85, 0.4, 1)
WARN = (0.95, 0.75, 0.3, 1)


def available():
    """Does this system have anything to set up?"""
    return store.ON_ANDROID or bool(permissions.desktop_pages())


def _text(text, height, size=11, color=(0.7, 0.7, 0.7, 1)):
    lab = Label(text=text, font_size=sp(size), halign="left", valign="top",
                size_hint_y=None, height=dp(height), color=color)
    lab.bind(size=lambda w, v: setattr(w, "text_size", (v[0], None)))
    return lab


class PermissionsBlock(BoxLayout):
    def __init__(self, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(6), **kw)
        self.bind(minimum_height=self.setter("height"))
        self.refresh()

    def refresh(self):
        self.clear_widgets()
        self.add_widget(Label(text="Permissions", font_size=sp(15), size_hint_y=None,
                              height=dp(26)))
        if store.ON_ANDROID:
            self._phone()
        elif permissions.desktop_pages():
            self._desktop()
        else:
            self.add_widget(_text("Nothing to set up on this system: no tool needs a "
                                  "permission here.", 22))

    def _row(self, title, state, used, color, *buttons):
        row = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(6))
        txt = Label(text=f"[b]{title}[/b]\n{state}  -  used by: {used}", markup=True,
                    font_size=sp(11), halign="left", valign="middle", color=color)
        txt.bind(size=lambda w, v: setattr(w, "text_size", (v[0], None)))
        row.add_widget(txt)
        for text, fn in buttons:
            b = Button(text=text, size_hint_x=None, width=dp(92), font_size=sp(12))
            b.bind(on_release=lambda *a, f=fn: f())
            row.add_widget(b)
        self.add_widget(row)

    def _phone(self):
        self.add_widget(_text(
            "Srboli asks for nothing when installed. Each tool asks the first time you "
            "open it. You can allow or check them all here. Srboli only touches the "
            "folders you pick.", 52))
        try:
            from core import overlay_android
            floating = overlay_android.is_on()
        except Exception:
            floating = False
        for kind, title, granted, used in permissions.rows(
                store.has_full_storage_access(), store.has_notification_permission(),
                store.has_microphone(), floating):
            if kind == "floating":
                self._row(title, "Allowed" if granted else "Not allowed", used,
                          GOOD if granted else WARN,
                          *([] if granted else [("Open in Settings", self._open_access),
                                                ("App info", self._open_info)]))
                if not granted:
                    self.add_widget(_text(permissions.RESTRICTED_HELP, 80))
            else:
                self._row(title, "Allowed" if granted else "Not allowed", used,
                          GOOD if granted else WARN,
                          *([] if granted else [("Allow", lambda k=kind: self._allow(k))]))

    def _desktop(self):
        self.add_widget(_text("Windows and macOS decide per app. Open the page, then switch "
                              "Srboli (or desktop apps) on.", 36))
        for title, used, uri in permissions.desktop_pages():
            self._row(title, "Check in system settings", used, WARN,
                      ("Open in Settings", lambda u=uri: permissions.open_page(u)))

    def _open_access(self):
        from core import overlay_android
        overlay_android.open_overlay_settings()

    def _open_info(self):
        from core import overlay_android
        overlay_android.open_app_info()

    def _allow(self, kind):
        if kind == "storage":
            store.request_basic_permissions()
            store.request_full_storage_access()
        elif kind == "mic":
            store.request_microphone()
        else:
            store.request_notification_permission()
