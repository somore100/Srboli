"""Remove stranded text-selection handles.

Kivy draws the two teardrop handles and the Select All / Copy bubble on the
*Window*, not inside the TextInput. When the popup (or screen) that owns the
TextInput goes away while a selection is active, they stay behind and float
over the next screen: "selecting air". clear() takes them down; install()
calls it whenever a popup closes or the screen changes.
"""


def _text_inputs(root):
    from kivy.uix.textinput import TextInput
    try:
        tops = list(root.children) if not hasattr(root, "walk") else [root]
        return [w for t in tops for w in t.walk() if isinstance(w, TextInput)]
    except Exception:
        return []


def clear(root=None):
    """Drop the selection and hide handles for every TextInput under `root`
    (a popup, say), then sweep handles left over in the Window. With no
    `root` only strays are swept, and only if no TextInput is in use."""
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
    if any(t.focus or t.selection_text for t in _text_inputs(Window)):
        return 0                     # a live selection somewhere: leave it alone
    n = 0
    for w in list(Window.children):
        if isinstance(w, (Selector, TextInputCutCopyPaste)):
            try:
                Window.remove_widget(w)
                n += 1
            except Exception:
                pass
    return n


def install():
    """Clear handles when any popup closes. Call once, after Kivy's window exists."""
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
            from kivy.clock import Clock
            Clock.schedule_once(lambda dt: clear(), 0)
        except Exception:
            pass
        return r

    ModalView.dismiss = dismiss
    ModalView._srboli_handles = True
