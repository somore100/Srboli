# core/hover.py - rest the mouse on a button to read what it does.
# A button says so itself with a `tip` attribute; the common buttons and the
# Dashboard tiles are covered by the table below. Desktop only.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.utils import platform

DELAY = 0.6

TIPS = {
    "< back": "Go back",
    "back": "Go back",
    "cancel": "Close without doing anything",
    "close": "Close this window",
    "x": "Close or remove",
    "save": "Save your changes",
    "copy": "Copy to the clipboard",
    "copy result": "Copy the result to the clipboard",
    "copy output": "Copy the output to the clipboard",
    "paste": "Paste from the clipboard",
    "clear": "Empty the fields",
    "clear list": "Remove every item from the list",
    "start": "Start",
    "stop": "Stop what is running",
    "reset": "Put everything back to the beginning",
    "delete": "Delete the selected item",
    "remove": "Take it off the list",
    "rename": "Give it a new name",
    "open": "Open the selected item",
    "add": "Add a new item",
    "add selected": "Add the selected files to the list",
    "up": "Go to the folder above",
    "undo": "Take back the last step",
    "redo": "Do the undone step again",
    "apply": "Use these settings now",
    "preview": "See the result before changing anything",
    "refresh": "Read the list again",
    "import": "Load from a file",
    "export": "Save to a file",
    "export json": "Save the data as a JSON file",
    "save png": "Save the picture as a PNG file",
    "edit": "Change the selected item",
    "select": "Choose this one",
    "generate": "Make a new result",
    "analyze": "Look through the data and report",
    "download": "Download to your folder",
    "send": "Send your message",
    "choose...": "Pick a file or folder",
    "folder...": "Choose where files are saved",
    "use this folder": "Save or work in this folder",
    "skip": "Skip this one",
    "hide": "Hide it",
    "create": "Create it",
    "split": "Cut into parts",
    "discard": "Throw away the changes",
}


def describe(text, tip=None, route=None, descriptions=None):
    """The message for a button, or None when there is nothing useful to say."""
    if tip:
        return tip
    if route and descriptions and descriptions.get(route):
        return descriptions[route]
    return TIPS.get(" ".join((text or "").split()).lower())


def widget_at(widget, x, y):
    """The topmost visible Button under the window point, or None."""
    for child in list(widget.children):          # first child is drawn on top
        if child.opacity == 0 or not child.width or not child.height:
            continue
        inside = child.collide_point(*child.to_widget(x, y))
        if inside:
            found = widget_at(child, x, y)
            if found is not None:
                return found
            if isinstance(child, Button):
                return child
            if child.parent is Window:           # a popup hides what is below it
                return None
    return None


def supported():
    return platform in ("linux", "win", "macosx")


class Hover:
    def __init__(self, enabled, descriptions=None):
        self.enabled = enabled                   # callable: the user's setting
        self.descriptions = descriptions or {}
        self.label = None
        self._event = None
        Window.bind(mouse_pos=self.moved, on_touch_down=self.touched,
                    on_cursor_leave=self.hide)

    def touched(self, *a):
        self.hide()
        return False                             # never swallow the click

    def moved(self, _window, pos):
        self.hide()
        if self.enabled():
            self._event = Clock.schedule_once(lambda dt: self.show(*pos), DELAY)

    def text_at(self, x, y):
        button = widget_at(Window, x, y)
        if button is None or button.disabled:
            return None
        return describe(button.text, getattr(button, "tip", None),
                        getattr(button, "route", None), self.descriptions)

    def show(self, x, y):
        text = self.text_at(x, y)
        if not text or not self.enabled():
            return None
        label = Label(text=text, font_size=sp(12), size_hint=(None, None))
        label.texture_update()
        if label.texture_size[0] > dp(260):
            label.text_size = (dp(260), None)
            label.texture_update()
        label.size = (label.texture_size[0] + dp(16), label.texture_size[1] + dp(10))
        left = max(0, min(x + dp(12), Window.width - label.width))
        bottom = y - label.height - dp(14)
        label.pos = (left, bottom if bottom >= 0 else y + dp(14))
        with label.canvas.before:
            Color(0.06, 0.07, 0.09, 0.96)
            box = Rectangle(pos=label.pos, size=label.size)
        label.bind(pos=lambda w, v: setattr(box, "pos", v))
        Window.add_widget(label)
        self.label = label
        return label

    def hide(self, *a):
        if self._event is not None:
            self._event.cancel()
            self._event = None
        if self.label is not None:
            Window.remove_widget(self.label)
            self.label = None
