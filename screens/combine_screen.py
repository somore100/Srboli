# screens/combine_screen.py - "Combine": add files, set their order, make one file out of
# them: text files into one text, pictures and video frames into one picture.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner

from core import combine_core as core
from core import theme
from screens.scaffold import ToolScreen

LAYOUTS = {"Grid, 3 across": ("grid", 3), "Grid, 2 across": ("grid", 2),
           "Grid, 4 across": ("grid", 4), "Stacked": ("vertical", 1),
           "Side by side": ("horizontal", 1)}
FRAMES = {"4 frames per video": 4, "9 frames per video": 9, "16 frames per video": 16}


class CombineScreen(ToolScreen):
    title = "Combine"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.paths, self.busy = [], False
        top = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        for text, fn in (("Add files", self.add_files), ("Sort by name", self.sort),
                         ("Clear", self.clear)):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda w, fn=fn: fn())
            top.add_widget(b)
        self.body.add_widget(top)
        self.rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(self.rows)
        self.body.add_widget(scroll)

        options = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.layout_sp = Spinner(text="Grid, 3 across", values=list(LAYOUTS), font_size=sp(13))
        self.frames_sp = Spinner(text="9 frames per video", values=list(FRAMES), font_size=sp(13))
        options.add_widget(self.layout_sp)
        options.add_widget(self.frames_sp)
        self.body.add_widget(options)
        names = BoxLayout(size_hint_y=None, height=dp(32))
        self.headers = CheckBox(active=True, size_hint_x=None, width=dp(40))
        label = Label(text="Text files: put each file's name above its text", font_size=sp(12),
                      halign="left", valign="middle")
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
        names.add_widget(self.headers)
        names.add_widget(label)
        self.body.add_widget(names)
        go = Button(text="Combine", size_hint_y=None, height=dp(48), font_size=sp(16),
                    background_color=(0.25, 0.6, 0.35, 1))
        go.bind(on_release=lambda *a: self.run())
        self.body.add_widget(go)
        self.preview = Image(size_hint_y=None, height=0, fit_mode="contain")
        self.body.add_widget(self.preview)
        self.status = Label(size_hint_y=None, height=dp(64), font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.show_list()

    def say(self, message):
        self.status.text = message

    # -- the list ----------------------------------------------------------
    def add(self, paths):
        for p in paths:
            if os.path.isfile(p) and p not in self.paths:
                self.paths.append(p)
        self.show_list()

    def sort(self):
        self.paths.sort(key=lambda p: os.path.basename(p).lower())
        self.show_list()

    def clear(self):
        self.paths = []
        self.preview.source, self.preview.height = "", 0
        self.say("")
        self.show_list()

    def move(self, i, step):
        j = i + step
        if 0 <= j < len(self.paths):
            self.paths[i], self.paths[j] = self.paths[j], self.paths[i]
            self.show_list()

    def remove(self, i):
        del self.paths[i]
        self.show_list()

    def show_list(self):
        self.rows.clear_widgets()
        if not self.paths:
            self.rows.add_widget(Label(text="Add text files, pictures or videos.\nThey are put "
                                            "together in the order shown here.",
                                       size_hint_y=None, height=dp(60), font_size=sp(13),
                                       halign="center", color=theme.MUTED))
        for i, p in enumerate(self.paths):
            row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(4))
            name = Label(text=f"{i + 1}. {os.path.basename(p)}", font_size=sp(13), shorten=True,
                         shorten_from="center", halign="left", valign="middle")
            name.bind(size=lambda w, v: setattr(w, "text_size", v))
            row.add_widget(name)
            for text, fn in (("Up", lambda i=i: self.move(i, -1)),
                             ("Down", lambda i=i: self.move(i, 1)),
                             ("Remove", lambda i=i: self.remove(i))):
                b = Button(text=text, font_size=sp(11), size_hint_x=None,
                           width=dp(64 if text == "Remove" else 48))
                b.bind(on_release=lambda w, fn=fn: fn())
                row.add_widget(b)
            self.rows.add_widget(row)

    def _home(self):
        if core.on_android():
            from core import android_storage
            return android_storage.shared_storage_root() or os.path.expanduser("~")
        return os.path.expanduser("~")

    def add_files(self):
        chooser = FileChooserIconView(path=self._home(), multiselect=True)
        use = Button(text="Add the selected files", size_hint_y=None, height=dp(44))
        layout = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(use)
        popup = Popup(title="Add files (pick several)", content=layout, size_hint=(0.92, 0.92))

        def pick(*a):
            popup.dismiss()
            self.add(list(chooser.selection))
        use.bind(on_release=pick)
        popup.open()

    # -- making the file ---------------------------------------------------
    def out_dir(self):
        return os.path.join(os.path.dirname(os.path.abspath(self.paths[0])), "Srboli combined")

    def run(self):
        if self.busy:
            return
        try:
            core.plan(self.paths)
        except core.CombineError as e:
            self.say(str(e))
            return
        layout, cols = LAYOUTS[self.layout_sp.text]
        job = (list(self.paths), self.out_dir(), layout, cols, FRAMES[self.frames_sp.text],
               self.headers.active)
        self.busy = True
        self.say("Combining...")

        def progress(n, total):
            Clock.schedule_once(lambda dt: self.busy and self.say(f"Reading {n} of {total}..."))

        def work():
            out, about, error = "", "", ""
            try:
                out, about = core.combine(*job, progress=progress)
            except Exception as e:
                error = str(e)
            finally:
                if core.on_android():
                    from jnius import detach
                    detach()
            Clock.schedule_once(lambda dt: self._made(out, about, error))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _made(self, out, about, error):
        self.busy = False
        if error:
            self.say(error)
            return
        picture = out.lower().endswith(".jpg")
        self.preview.source = out if picture else ""
        self.preview.height = dp(180) if picture else 0
        if picture:
            self.preview.reload()
        self.say(f"Saved ({about}):\n{out}")
