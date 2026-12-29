# screens/settings_groups.py - Settings as groups that open one at a time, or as the one
# long page it used to be. The screen builds its page as before; this cuts it at the
# headings and shows the pieces either way.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button

from core import theme

# (key, title, what is inside)
PAGES = [
    ("look", "Look", "theme, buttons, file pickers"),
    ("home", "Home screen", "which tools show, and where"),
    ("startup", "Start-up and updates", "how fast it opens, new versions"),
    ("data", "Files and data", "where things are kept, permissions"),
    ("extras", "Extras", "AI, background service, helper programs"),
    ("help", "Help and testing", "tests, feedback, reset"),
    ("legacy", "Legacy", "old looks, one long page"),
]


def top_down(widget):
    """The widget and everything on it, in the order it is read."""
    yield widget
    for child in reversed(widget.children):
        yield from top_down(child)


class SettingsGroups:
    def __init__(self, scroll, content, marks):
        """marks: {heading widget: page key}. A heading and what follows it, up to the
        next heading, is one section; what comes before the first stays on top."""
        self.scroll, self.content = scroll, content
        self.mode, self.opened = "page", None
        self.top, self.sections = [], []              # sections: [(page key, box)]
        box = None
        for widget in list(reversed(content.children)):
            if widget in marks:
                box = BoxLayout(orientation="vertical", spacing=content.spacing,
                                size_hint_y=None)
                box.bind(minimum_height=box.setter("height"))
                self.sections.append((marks[widget], box))
            if box is None:
                self.top.append(widget)
            else:
                content.remove_widget(widget)
                box.add_widget(widget)
        self.headers = {}
        for key, title, about in PAGES:
            b = Button(markup=True, size_hint_y=None, height=dp(52), font_size=sp(14),
                       halign="left", valign="middle", text_size=(dp(320), dp(52)),
                       background_color=theme.header_colour())
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])),
                   on_release=lambda w, k=key: self.toggle(k))
            self.headers[key] = (b, title, about)

    def show(self, mode, opened=None):
        self.mode, self.opened = mode, opened
        self.content.clear_widgets()
        for widget in self.top:
            self.content.add_widget(widget)
        if mode == "page":
            for _key, box in self.sections:
                self.content.add_widget(box)
            return
        for key, (header, title, about) in self.headers.items():
            boxes = [box for k, box in self.sections if k == key]
            if not boxes:
                continue
            header.text = (f"[b][{'-' if key == opened else '+'}]  {title}[/b]\n"
                           f"[size={int(sp(11))}]       {about}[/size]")
            self.content.add_widget(header)
            if key == opened:
                for box in boxes:
                    self.content.add_widget(box)

    def toggle(self, key):
        self.show("groups", None if self.opened == key else key)
        Clock.schedule_once(lambda dt: self._to_top(self.headers[key][0]), 0.1)

    def _to_top(self, widget):
        spare = self.content.height - self.scroll.height
        if spare <= 0:
            self.scroll.scroll_y = 1
            return
        below = widget.top - self.content.y - self.scroll.height
        self.scroll.scroll_y = max(0.0, min(1.0, below / spare))

    def widgets(self):
        """Every setting, open or not, in page order."""
        for widget in self.top:
            yield from top_down(widget)
        order = [key for key, _t, _a in PAGES] if self.mode == "groups" else None
        boxes = [box for _k, box in self.sections] if order is None else \
            [box for key in order for k, box in self.sections if k == key]
        for box in boxes:
            yield from top_down(box)

    def reveal(self, widget):
        """Open the group `widget` is in. True when the page had to change."""
        if self.mode == "page":
            return False
        boxes = {box: key for key, box in self.sections}
        while widget is not None and widget is not self.content:
            if widget in boxes:
                if boxes[widget] == self.opened:
                    return False
                self.show("groups", boxes[widget])
                return True
            widget = widget.parent
        return False
