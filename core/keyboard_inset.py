# core/keyboard_inset.py - keep the on-screen keyboard from covering a text box.
#
# Kivy's SDL2 Android build reports keyboard_height as 0 and, with the default
# softinput_mode, leaves the window alone - so a box in the bottom row of a screen
# (the "Your answer" box in Learn, "Your next step" in Math Steps) sits behind the
# keyboard: you type blind and the text only shows once Check hides the keyboard.
# KeyboardLift asks Android how tall the keyboard is and pads the screen's bottom by
# that much while one of its boxes has focus. Off Android it does nothing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.utils import platform

POLL = 0.15


def ime_height_px():
    """Height of the on-screen keyboard in pixels (0 when hidden, unknown or off Android)."""
    if platform != "android":
        return 0
    try:
        from jnius import autoclass
        act = autoclass("org.kivy.android.PythonActivity").mActivity
        decor = act.getWindow().getDecorView()
        if autoclass("android.os.Build$VERSION").SDK_INT >= 30:
            insets = decor.getRootWindowInsets()
            kinds = autoclass("android.view.WindowInsets$Type")
            if insets is None:
                return 0
            ime = insets.getInsets(kinds.ime()).bottom
            nav = insets.getInsets(kinds.navigationBars()).bottom
            return max(0, ime - nav)
        rect = autoclass("android.graphics.Rect")()
        decor.getWindowVisibleDisplayFrame(rect)
        return max(0, decor.getRootView().getHeight() - rect.bottom
                   - KeyboardLift.nav_guess)
    except Exception:
        return 0


class KeyboardLift:
    """Pad `root`'s bottom by the keyboard height while a watched TextInput is focused."""
    nav_guess = 0

    def __init__(self, root, height_fn=ime_height_px):
        self.root = root
        self.height_fn = height_fn
        self.base = list(root.padding)
        self._inputs = []
        self._ev = None

    def watch(self, *inputs):
        for ti in inputs:
            self._inputs.append(ti)
            ti.bind(focus=self._on_focus)

    def _on_focus(self, *a):
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._tick, POLL)
        self._tick(0)

    def _focused(self):
        return any(t.focus for t in self._inputs)

    def _tick(self, dt):
        h = self.height_fn() if self._focused() or self.root.padding[3] > self.base[3] else 0
        want = self.base[:3] + [self.base[3] + h]
        if list(self.root.padding) != want:
            self.root.padding = want
        if not self._focused() and h == 0:
            if self._ev is not None:
                self._ev.cancel()
                self._ev = None
            return False
        return True


class PopupLift:
    """Keep a Popup above the on-screen keyboard: while one of its boxes has focus the popup is
    anchored at the top and shortened to the room the keyboard leaves, so its buttons stay
    reachable. When the keyboard goes it gets its old size back. Off Android it does nothing."""

    def __init__(self, popup, *inputs, height_fn=ime_height_px, window_height=None):
        self.popup = popup
        self.height_fn = height_fn
        self._win_h = window_height
        self._inputs = list(inputs)
        self._saved = None
        self._ev = None
        for ti in inputs:
            ti.bind(focus=self._on_focus)
        popup.bind(on_dismiss=lambda *a: self._stop())

    def _window_height(self):
        if self._win_h:
            return self._win_h()
        from kivy.core.window import Window
        return Window.height

    def _on_focus(self, *a):
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._tick, POLL)
        self._tick(0)

    def _focused(self):
        return any(t.focus for t in self._inputs)

    def _stop(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None
        self._restore()

    def _restore(self):
        if self._saved is not None:
            self.popup.size_hint, self.popup.pos_hint = self._saved
            self.popup.size_hint_y = self._saved[0][1]
            self._saved = None

    def _tick(self, dt):
        p = self.popup
        h = self.height_fn() if (self._focused() or self._saved is not None) else 0
        if h > 0:
            if self._saved is None:
                self._saved = (tuple(p.size_hint), dict(p.pos_hint))
            room = max(self._window_height() - h - 40, 160)
            p.size_hint_y = None
            p.height = room
            p.pos_hint = {"center_x": 0.5, "top": 1}
        elif not self._focused():
            self._restore()
            self._stop()
            return False
        return True


# ── a focused box whose keyboard was closed ─────────────────────────────────────
# On Android the Back button (or the keyboard's own "hide" key) closes the keyboard but
# Kivy keeps the box focused. Tapping that box again then does nothing - Kivy only asks
# for the keyboard when focus *changes* - so the search box looked dead after the first
# use. Fix: a tap on a box that is focused while no keyboard is showing re-focuses it.
def should_reopen(focused, tapped, ime_px):
    return bool(focused and tapped and ime_px <= 0)


def install_reopen(text_input_cls, ime=ime_height_px, clock=Clock):
    """Patch TextInput.on_touch_down (Android only, called from core/kivy_patches)."""
    orig = text_input_cls.on_touch_down

    def on_touch_down(self, touch):
        reopen = False
        try:
            tapped = not self.disabled and self.collide_point(*touch.pos)
            reopen = tapped and self.focus and should_reopen(True, True, ime())
        except Exception:
            pass
        # the box still gets the touch, so holding it keeps showing Paste
        handled = orig(self, touch)
        if reopen:
            def again(dt):
                self.focus = False
                clock.schedule_once(lambda dt: setattr(self, "focus", True), 0)
            clock.schedule_once(again, 0)
        return handled

    text_input_cls.on_touch_down = on_touch_down
    return on_touch_down
