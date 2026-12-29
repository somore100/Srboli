# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Remove stranded text-selection handles.

Kivy draws the two teardrop handles and the Select All / Copy bubble on the
*Window*, not inside the TextInput. When the popup (or screen) that owns the
TextInput goes away while a selection is active, they stay behind and float
over the next screen: "selecting air". clear() takes them down; install()
calls it whenever a popup closes and shortly after any touch.

A handle or bubble is a stray when its TextInput is no longer on screen, or is
not focused and has nothing selected. Handles of a TextInput the user is still
working in are never touched.
"""


def _text_inputs(root):
    from kivy.uix.textinput import TextInput
    try:
        tops = list(root.children) if not hasattr(root, "walk") else [root]
        return [w for t in tops for w in t.walk() if isinstance(w, TextInput)]
    except Exception:
        return []


def _owner(w):
    return getattr(w, "target", None) or getattr(w, "textinput", None)


def _is_stray(w):
    owner = _owner(w)
    if owner is None:
        return True
    try:
        if owner.get_root_window() is None:          # popup closed / screen left
            return True
        return not owner.focus and not owner.selection_text
    except Exception:
        return True


def clear(root=None):
    """Drop the selection and hide handles for every TextInput under `root` (a
    popup, say), then remove every stray handle/bubble left on the Window.
    Returns how many widgets were removed."""
    try:
        from kivy.core.window import Window
        from kivy.uix.textinput import Selector, TextInputCutCopyPaste
    except Exception:
        return 0
    for ti in (_text_inputs(root) if root is not None else []):
        try:
            if ti.focus:
                ti.focus = False
            ti.cancel_selection()
            ti._hide_handles(Window)
            ti._hide_cut_copy_paste(Window)
        except Exception:
            pass
    n = 0
    for w in list(Window.children):
        if isinstance(w, (Selector, TextInputCutCopyPaste)) and _is_stray(w):
            try:
                Window.remove_widget(w)
                n += 1
            except Exception:
                pass
    if n:
        try:
            import core.advlog as _al
            _al.did(f"removed {n} stray selection handle(s)", "ui")
        except Exception:
            pass
    return n


def _sweep_soon(*delays):
    from kivy.clock import Clock
    for d in delays:
        Clock.schedule_once(lambda dt: clear(), d)


def install():
    """Clear handles when any popup closes, and sweep shortly after touches.
    Call once, after Kivy's window exists."""
    from kivy.uix.modalview import ModalView
    if getattr(ModalView, "_srboli_handles", False):
        return
    _orig = ModalView.dismiss

    # NOTE: Kivy's Clock/bind look callbacks up by __name__, so the
    # replacement keeps the original method's name.
    def dismiss(self, *a, **kw):
        clear(self)
        r = _orig(self, *a, **kw)
        try:
            _sweep_soon(0, 0.2, 0.7)           # the owner is gone by the next frame
        except Exception:
            pass
        return r

    ModalView.dismiss = dismiss
    ModalView._srboli_handles = True
    try:
        from kivy.core.window import Window
        Window.bind(on_touch_up=lambda *a: _sweep_soon(0.25))
    except Exception:
        pass
