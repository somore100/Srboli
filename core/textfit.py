# core/textfit.py - keep long text inside its widget. A Kivy Label without a
# text_size draws one long line, straight past the edges of its button or popup.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.metrics import dp
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView

PAD = dp(12)
_installed = False


def fit(w):
    """Wrap (Label) or wrap / shorten (Button) the text to the widget's width.
    Widgets that already set a text_size, or whose width follows their text, are left alone."""
    if not isinstance(w, Label) or w.size_hint_x is None or list(w.text_size) != [None, None]:
        return
    button = hasattr(w, "state")
    if w.halign == "auto":
        w.halign = "center"
    if button:
        w.valign = "middle"
        if "\n" not in w.text:
            w.shorten, w.shorten_from = True, "right"

    def upd(inst, *a):
        inst.text_size = (max(inst.width - PAD, 1), inst.height if button else None)

    w.bind(size=upd)
    upd(w)


def fit_tree(root):
    for w in root.walk(restrict=True):
        fit(w)


def install():
    """Every popup: fit its texts when it opens."""
    global _installed
    if _installed:
        return
    original = ModalView.on_open

    def on_open(self, *a):
        fit_tree(self)
        return original(self, *a)

    ModalView.on_open = on_open
    _installed = True
