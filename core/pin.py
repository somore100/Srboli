# core/pin.py - the "Pin" button: keep Srboli above other windows.
# Desktop only: a phone app can't float over others this way.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.utils import platform

from core import theme

BACK = ("< Back", "Back", "Settings")      # "Settings": the Dashboard's corner
TIP_OFF = "Keep Srboli above other windows"
TIP_ON = "Stop keeping Srboli above other windows"


def supported():
    return platform in ("linux", "win", "macosx") and hasattr(Window, "always_on_top")


class PinButton(Button):
    def __init__(self, **kw):
        kw.setdefault("font_size", sp(12))
        super().__init__(size_hint_x=None, width=dp(72), **kw)
        self._plain = list(self.background_color)     # the theme's own colour
        self.bind(on_release=lambda *a: self.toggle())
        Window.bind(always_on_top=lambda *a: self.refresh())
        self.refresh()

    def toggle(self):
        Window.always_on_top = not Window.always_on_top

    def refresh(self):
        on = bool(Window.always_on_top)
        self.text = "Pinned" if on else "Pin"
        self.tip = TIP_ON if on else TIP_OFF
        self.background_color = theme.ACCENT if on else self._plain


def _find_back(widget, words=BACK):
    if isinstance(widget, Button) and widget.text in words:
        return widget
    for child in widget.children:
        found = _find_back(child, words)
        if found is not None:
            return found
    return None


def attach(screen, enabled=True):
    """Add (or remove) the Pin button next to the screen's Back button."""
    if screen is None or not supported():
        return None
    old = getattr(screen, "_pin_button", None)
    if not enabled:
        if old is not None and old.parent is not None:
            old.parent.remove_widget(old)
        screen._pin_button = None
        if Window.always_on_top:
            Window.always_on_top = False
        return None
    if old is not None and old.parent is not None:
        return old                  # (a screen that rebuilt itself lost it)
    words = BACK if screen.name == "dashboard" else BACK[:2]
    back = _find_back(screen, words)
    if back is None or back.parent is None:
        return None
    row = back.parent
    pin = PinButton()
    if getattr(row, "orientation", "") != "horizontal":
        # a full-width Back at the bottom: share its line with the pin
        at = row.children.index(back)
        line = BoxLayout(size_hint_y=None, height=back.height, spacing=dp(6))
        row.remove_widget(back)
        line.add_widget(back)
        row.add_widget(line, index=at)
        row = line
    pin.size_hint_y = back.size_hint_y
    if back.size_hint_y is None:
        pin.height = back.height
    pin.pos_hint = dict(back.pos_hint)
    row.add_widget(pin, index=row.children.index(back))     # right after Back
    screen._pin_button = pin
    return pin
