# screens/ai_format_popup.py - "copy the format, paste the answer": see core/ai_format.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput


def open_popup(title, format_text, add):
    """add(pasted text) -> the message to show."""
    layout = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
    status = Label(text="1. Copy the format and put it into any AI, with what you want.\n"
                        "2. Paste its answer here and press Add.",
                   size_hint_y=None, height=dp(84), font_size=sp(12), halign="center",
                   valign="middle")
    status.bind(size=lambda w, v: setattr(w, "text_size", v))
    copy = Button(text="Copy the format", size_hint_y=None, height=dp(44))
    box = TextInput(hint_text="Paste the AI's answer here", font_size=sp(12))
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
    paste, go, close = Button(text="Paste"), Button(text="Add"), Button(text="Close")
    for w in (paste, go, close):
        row.add_widget(w)
    for w in (status, copy, box, row):
        layout.add_widget(w)
    popup = Popup(title=title, content=layout, size_hint=(0.92, 0.9))

    def do_copy(*a):
        Clipboard.copy(format_text)
        status.text = "Copied. Put it into an AI and add what you want at the end."

    def do_add(*a):
        status.text = add(box.text)

    copy.bind(on_release=do_copy)
    paste.bind(on_release=lambda *a: setattr(box, "text", Clipboard.paste() or ""))
    go.bind(on_release=do_add)
    close.bind(on_release=lambda *a: popup.dismiss())
    popup.open()
    popup.parts = {"copy": copy, "box": box, "add": go, "status": status}
    return popup
