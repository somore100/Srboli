# screens/script_builder_screen.py - Script Builder: make a script from steps.
# Add steps (zip files, copy, delete old files, rename...), tap a value to change it
# (earlier values are offered as presets), and the script appears below as Bash,
# PowerShell or Python. Copy it or save it. The tool never runs the script.
# "Ask AI" can draft the steps from plain words. Logic: core/script_builder_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

import app_data
from core import script_builder_core as S
from core import theme
from core.keyboard_inset import PopupLift
from screens.scaffold import ToolScreen

ACCENT = (0.25, 0.45, 0.80, 1)
CARD = (0.15, 0.16, 0.19, 1)
FIELD = (0.20, 0.21, 0.25, 1)
BAD = (0.55, 0.25, 0.25, 1)


def _label(text, size=12, color=(0.85, 0.85, 0.85, 1), height=None):
    lb = Label(text=text, font_size=sp(size), color=color, halign="left", valign="middle",
               size_hint_y=None, height=height or dp(22))
    lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    if height is None:
        lb.bind(texture_size=lambda w, ts: setattr(w, "height", max(dp(22), ts[1] + dp(4))))
    return lb


class ScriptBuilderScreen(ToolScreen):
    title = "Script Builder"

    def __init__(self, **kw):
        super().__init__(**kw)
        st = S.load_state()
        self.steps = st["steps"]
        self.presets = st["presets"]
        self.target = st["target"] or S.default_target(sys.platform)

        bar = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self.target_spin = Spinner(text=self.target, values=S.TARGETS, font_size=sp(12),
                                   size_hint_x=0.34)
        self.target_spin.bind(text=self._on_target)
        add = Button(text="Add step", font_size=sp(12), background_color=ACCENT)
        add.bind(on_release=lambda *a: self.add_popup())
        self.ai_btn = Button(text="Ask AI", font_size=sp(12), size_hint_x=0.26)
        self.ai_btn.bind(on_release=lambda *a: self.ask_ai())
        for w in (self.target_spin, add, self.ai_btn):
            bar.add_widget(w)
        self.body.add_widget(bar)

        sv = ScrollView(do_scroll_x=False, size_hint_y=0.55)
        self.grid = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        self.grid.bind(minimum_height=self.grid.setter("height"))
        sv.add_widget(self.grid)
        self.body.add_widget(sv)

        self.preview = TextInput(readonly=True, font_name="RobotoMono-Regular",
                                 font_size=sp(11), size_hint_y=0.45)
        self.body.add_widget(self.preview)
        row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
        for text, cb in (("Copy script", self.copy_script), ("Save to a file", self.save_script),
                         ("Clear all", self.clear_all)):
            b = Button(text=text, font_size=sp(12))
            b.bind(on_release=lambda *a, cb=cb: cb())
            row.add_widget(b)
        self.body.add_widget(row)
        self.status = _label("", 11, theme.SUCCESS)
        self.body.add_widget(self.status)
        self.render()

    # ----- showing -----
    def on_pre_enter(self, *a):
        from screens import ai_ui
        ai_ui.sync_button(self.ai_btn, "script_builder", dp(40))

    def render(self):
        self.grid.clear_widgets()
        if not self.steps:
            self.grid.add_widget(_label("No steps yet. Press Add step, or Ask AI to draft "
                                        "them from a sentence.", 12, (0.65, 0.65, 0.65, 1)))
        for i, step in enumerate(self.steps):
            self.grid.add_widget(self._card(i, step))
        self.preview.text = S.generate(self.steps, self.target)
        S.save_state(self.steps, self.presets, self.target)

    def _card(self, i, step):
        spec = S.ACTIONS[step["action"]]
        card = BoxLayout(orientation="vertical", size_hint_y=None, padding=dp(6),
                         spacing=dp(4))
        from kivy.graphics import Color, RoundedRectangle
        with card.canvas.before:
            Color(*CARD)
            rect = RoundedRectangle(radius=[dp(8)])
        card.bind(pos=lambda w, v: setattr(rect, "pos", v),
                  size=lambda w, v: setattr(rect, "size", v))
        head = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4))
        head.add_widget(_label(f"[b]{i + 1}. {spec['label']}[/b]", 13, (1, 1, 1, 1), dp(34)))
        head.children[0].markup = True
        for text, cb, color in (("^", lambda i=i: self.move(i, -1), None),
                                ("v", lambda i=i: self.move(i, 1), None),
                                ("X", lambda i=i: self.remove(i), BAD)):
            b = Button(text=text, size_hint_x=None, width=dp(38), font_size=sp(12))
            if color:
                b.background_color = color
            b.bind(on_release=lambda *a, cb=cb: cb())
            head.add_widget(b)
        card.add_widget(head)
        height = dp(34) + dp(8) + dp(4)
        for f in spec["fields"]:
            val = step["values"][f["key"]]
            b = Button(text=f"{f['label']}:  {val if val != '' else '(none)'}",
                       font_size=sp(11), size_hint_y=None, height=dp(34),
                       halign="left", valign="middle", background_color=FIELD)
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(12), None)))
            b.bind(on_release=lambda *a, i=i, f=f: self.edit_popup(i, f))
            card.add_widget(b)
            height += dp(34) + dp(4)
        card.height = height
        return card

    # ----- steps -----
    def add_step(self, action):
        self.steps.append(S.new_step(action))
        self.render()

    def move(self, i, d):
        j = i + d
        if 0 <= j < len(self.steps):
            self.steps[i], self.steps[j] = self.steps[j], self.steps[i]
            self.render()

    def remove(self, i):
        if 0 <= i < len(self.steps):
            del self.steps[i]
            self.render()

    def clear_all(self):
        self.steps = []
        self.render()
        self.status.text = ""

    def set_value(self, i, key, value):
        step = self.steps[i]
        clean = S.clean_values(step["action"], {key: value})
        step["values"].update(clean)
        S.remember(self.presets, step["action"], key, step["values"][key])
        self.render()

    def _on_target(self, *a):
        if self.target_spin.text != self.target:
            self.target = self.target_spin.text
            self.render()

    # ----- popups -----
    def add_popup(self):
        col = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        pop = Popup(title="Add a step", content=col, size_hint=(0.92, 0.8))
        sv = ScrollView(do_scroll_x=False)
        grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        for name, spec in S.ACTIONS.items():
            b = Button(text=f"[b]{spec['label']}[/b]\n{spec['about']}", markup=True,
                       font_size=sp(12), size_hint_y=None, height=dp(62),
                       halign="left", valign="middle")
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(12), None)))
            b.bind(on_release=lambda *a, n=name: (pop.dismiss(), self.add_step(n)))
            grid.add_widget(b)
        sv.add_widget(grid)
        col.add_widget(sv)
        close = Button(text="Cancel", size_hint_y=None, height=dp(40))
        close.bind(on_release=lambda *a: pop.dismiss())
        col.add_widget(close)
        pop.open()

    def edit_popup(self, i, field):
        step = self.steps[i]
        cur = step["values"][field["key"]]
        col = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        pop = Popup(title=field["label"], content=col, size_hint=(0.92, 0.85))
        if field["kind"] == "choice":
            for o in field["options"]:
                b = Button(text=o, font_size=sp(13), size_hint_y=None, height=dp(48),
                           background_color=ACCENT if o == cur else FIELD)
                b.bind(on_release=lambda *a, o=o: (pop.dismiss(), self.set_value(i, field["key"], o)))
                col.add_widget(b)
            col.add_widget(Label())
            cancel = Button(text="Cancel", size_hint_y=None, height=dp(40))
            cancel.bind(on_release=lambda *a: pop.dismiss())
            col.add_widget(cancel)
            pop.size_hint = (0.92, 0.55)
            pop.open()
            return
        ti = TextInput(text=cur, multiline=False, font_size=sp(14), size_hint_y=None,
                       height=dp(42))
        col.add_widget(_label(self._hint(field), 11, (0.7, 0.7, 0.75, 1)))
        col.add_widget(ti)
        presets = [p for p in S.presets_for(self.presets, step["action"], field) if p != cur]
        if presets:
            col.add_widget(_label("Or pick one used before:", 11, (0.7, 0.7, 0.75, 1)))
            sv = ScrollView(do_scroll_x=False)
            grid = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
            grid.bind(minimum_height=grid.setter("height"))
            for p in presets:
                b = Button(text=p, font_size=sp(12), size_hint_y=None, height=dp(38),
                           background_color=FIELD)
                b.bind(on_release=lambda *a, p=p: setattr(ti, "text", p))
                grid.add_widget(b)
            sv.add_widget(grid)
            col.add_widget(sv)
        else:
            col.add_widget(Label())
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        ok = Button(text="OK", background_color=(0.2, 0.55, 0.2, 1))
        cancel = Button(text="Cancel")
        row.add_widget(ok)
        row.add_widget(cancel)
        col.add_widget(row)

        def done(*a):
            pop.dismiss()
            self.set_value(i, field["key"], ti.text)
        ok.bind(on_release=done)
        ti.bind(on_text_validate=done)
        cancel.bind(on_release=lambda *a: pop.dismiss())
        PopupLift(pop, ti)
        pop.open()
        Clock.schedule_once(lambda dt: setattr(ti, "focus", True), 0.2)

    @staticmethod
    def _hint(field):
        k = field["kind"]
        if k == "folder":
            return "A folder path. A dot (.) means the folder the script runs in."
        if k == "number":
            return "A whole number."
        if k == "line":
            return "Written into the script exactly as you type it."
        if field["key"] in ("include", "exclude"):
            return "File names with * as a wildcard, e.g. *.jpg. Separate several with commas."
        return "Type it here."

    # ----- script -----
    def copy_script(self):
        Clipboard.copy(self.preview.text)
        self.status.color = theme.SUCCESS
        self.status.text = "Script copied."

    def save_script(self):
        d = app_data.subdir("scripts")
        ext = S.extension(self.target)
        n = 1
        while os.path.exists(os.path.join(d, f"script_{n}{ext}")):
            n += 1
        path = os.path.join(d, f"script_{n}{ext}")
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(self.preview.text)
            if ext != ".ps1":
                os.chmod(path, 0o755)
            self.status.color = theme.SUCCESS
            self.status.text = f"Saved: {path}"
        except OSError as e:
            self.status.color = (1, 0.6, 0.5, 1)
            self.status.text = f"Couldn't save: {e}"

    # ----- AI -----
    def ask_ai(self):
        from screens import ai_ui

        def go(text):
            def done(steps, err):
                if err:
                    return ai_ui.show_error(err)
                self.steps.extend(steps)
                self.render()
                self.status.color = theme.SUCCESS
                self.status.text = (f"The AI added {len(steps)} step(s). Check every one "
                                    "before you use the script.")
            ai_ui.work(lambda: S.ai_steps(text), done, title="Drafting steps...")
        ai_ui.ask("What should the script do?",
                  "e.g. zip all the jpg files in my Pictures folder, except the ones with "
                  "'draft' in the name, then delete tmp files older than a week",
                  go, button="Draft steps")
