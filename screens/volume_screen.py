# screens/volume_screen.py - Volume Splitter: many files into volumes under an
# upload limit, and back. The packing is in core/volume_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import theme
from core import volume_core as core
from core.explorer_core import human
from screens.scaffold import ToolScreen

BY_SIZE, BY_COUNT = "Max MB per volume", "Number of volumes"


def _row(*widgets, height=42):
    row = BoxLayout(size_hint_y=None, height=dp(height), spacing=theme.PAD["s"])
    for w in widgets:
        row.add_widget(w)
    return row


def _button(text, fn, **kw):
    b = Button(text=text, font_size=sp(13), **kw)
    b.bind(on_release=lambda *a: fn())
    return b


def _home():
    try:
        from core.android_storage import shared_storage_root
        return shared_storage_root() or os.path.expanduser("~")
    except Exception:
        return os.path.expanduser("~")


class VolumeScreen(ToolScreen):
    made = ""                       # where the last volumes went
    title = "Volume Splitter"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.paths = []
        self.thread = None
        self._cancel = threading.Event()
        self.body.add_widget(_row(_button("Add files", self.pick_files),
                                  _button("Add folder", self.pick_folder),
                                  _button("Clear", self.clear)))
        self.listing = TextInput(readonly=True, font_size=sp(12),
                                 hint_text="The files to share appear here")
        self.body.add_widget(self.listing)

        self.mode = Spinner(text=BY_SIZE, values=[BY_SIZE, BY_COUNT], font_size=sp(13))
        self.amount = TextInput(text="25", multiline=False, input_filter="float",
                                size_hint_x=0.35, font_size=sp(15))
        self.body.add_widget(_row(self.mode, self.amount))
        self.files_cap = TextInput(text="", multiline=False, input_filter="int",
                                   hint_text="any", size_hint_x=0.35, font_size=sp(15))
        cap_label = Label(text="Most files in one volume (empty = no limit)",
                          font_size=sp(12), halign="left", valign="middle")
        cap_label.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(_row(cap_label, self.files_cap))
        names = [n for _k, n in core.PACKINGS]
        self.packing = Spinner(text=names[2], values=names, size_hint_y=None,
                               height=dp(42), font_size=sp(13))
        self.body.add_widget(self.packing)
        self.out_dir = ""                       # empty: beside the first file
        more = _button("More options", self.toggle_more, size_hint_y=None, height=dp(36))
        self.more_btn = more
        self.body.add_widget(more)
        self.more = BoxLayout(orientation="vertical", size_hint_y=None, height=0,
                              spacing=theme.PAD["s"])
        self.name_in = TextInput(text="volume", multiline=False, font_size=sp(13),
                                 hint_text="Volume name")
        self.exclude_in = TextInput(multiline=False, font_size=sp(13),
                                    hint_text="Leave out, e.g. *.tmp, Thumbs.db")
        self.whole_box = CheckBox(size_hint_x=None, width=dp(36))
        whole = Label(text="Never cut a file into parts", font_size=sp(12), halign="left",
                      valign="middle")
        whole.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.out_btn = _button("Save to: beside the first file", self.pick_out)
        self.more_rows = [_row(self.name_in, self.exclude_in), _row(self.whole_box, whole),
                          _row(self.out_btn)]
        self.body.add_widget(self.more)
        for w in (self.exclude_in,):
            w.bind(text=lambda *a: self.preview())
        self.whole_box.bind(active=lambda *a: self.preview())
        for w in (self.mode, self.amount, self.files_cap):
            w.bind(text=lambda *a: self.preview())

        self.split_btn = _button("Split into volumes", self.split,
                                 background_color=theme.ACCENT)
        self.body.add_widget(_row(self.split_btn,
                                  _button("Cancel", self._cancel.set, size_hint_x=0.3)))
        self.body.add_widget(_row(_button("Join volumes back into files", self.pick_join)))
        self.status = Label(size_hint_y=None, height=dp(70), font_size=sp(12),
                            halign="center", valign="middle", color=theme.MUTED)
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

    def toggle_more(self):
        show = not self.more.children
        self.more.clear_widgets()
        for row in self.more_rows if show else []:
            self.more.add_widget(row)
        self.more.height = dp(42 * 3) + theme.PAD["s"] * 2 if show else 0
        self.more_btn.text = "Fewer options" if show else "More options"

    def pick_out(self):
        self._choose("Save the volumes in", "Use this folder",
                     lambda picked: self.set_out(picked[0]), folders=True)

    def set_out(self, folder):
        if os.path.isdir(folder):
            self.out_dir = folder
            self.out_btn.text = "Save to: " + folder

    def say(self, text):
        self.status.text = text

    def add(self, paths):
        have = {os.path.realpath(p) for p in self.paths}
        self.paths += [p for p in core.files_in(paths) if os.path.realpath(p) not in have]
        self.preview()

    def clear(self):
        self.paths = []
        self.preview()
        self.say("")

    def _plan(self):
        try:
            value = float(self.amount.text)
        except ValueError:
            raise core.VolumeError("Type a number.")
        cap = int(self.files_cap.text) if self.files_cap.text.strip() else None
        more = {"keep_whole": self.whole_box.active, "exclude": self.exclude_in.text}
        if self.mode.text == BY_COUNT:
            return core.make_plan(self.paths, count=int(value), max_files=cap, **more), None
        limit = int(value * 1_000_000)      # upload limits are counted this way
        return core.make_plan(self.paths, limit=limit, max_files=cap, **more), limit

    def preview(self):
        if not self.paths:
            self.listing.text = ""
            return
        total = sum(os.path.getsize(p) for p in self.paths if os.path.isfile(p))
        try:
            plan, _limit = self._plan()
        except (core.VolumeError, OSError) as e:
            self.listing.text = "\n".join(os.path.basename(p) for p in self.paths[:200])
            self.say(str(e))
            return
        lines = []
        for n, volume in enumerate(plan["volumes"][:100], 1):
            size = sum(p["length"] for p in volume)
            lines.append(f"Volume {n}  ({human(size)})")
            lines += [f"    {core.piece_name(p)}" for p in volume[:100]]
        self.listing.text = "\n".join(lines)
        self.listing.cursor = (0, 0)
        cut = sum(f["parts"] > 1 for f in plan["files"])
        self.say(f"{len(plan['files'])} files, {human(total)}: {len(plan['volumes'])} volume(s)"
                 + (f", {cut} file(s) cut into parts" if cut else "") + ".")

    # -- working -----------------------------------------------------------
    def _run(self, work):
        if self.thread and self.thread.is_alive():
            self.say("Still busy. Press Cancel to stop.")
            return
        self._cancel.clear()

        def job():
            try:
                message = work()
            except Exception as e:
                message = str(e)
            Clock.schedule_once(lambda dt: self.say(message))

        self.thread = threading.Thread(target=job, daemon=True)
        self.thread.start()

    def _progress(self, verb):
        return lambda done, total: Clock.schedule_once(
            lambda dt: self.say(f"{verb} {done} of {total}..."))

    def send_out(self):
        return {"folder": self.made}

    def split(self):
        if not self.paths:
            self.say("Add some files first.")
            return
        try:
            plan, limit = self._plan()
        except (core.VolumeError, OSError) as e:
            self.say(str(e))
            return
        packing = next(k for k, n in core.PACKINGS if n == self.packing.text)
        parent = self.out_dir or os.path.dirname(os.path.abspath(self.paths[0]))
        name = self.name_in.text
        self.say("Reading the files...")
        def work():
            self.made = core.write(plan, parent, packing, limit, self._progress("Volume"),
                                   self._cancel.is_set, name=name)
            return "Done. The volumes are in " + self.made
        self._run(work)

    def join(self, folder):
        self.say("Joining...")

        def work():
            out, count = core.join(folder, folder, self._progress("File"), self._cancel.is_set)
            return f"Done. {count} file(s), checked against the originals, are in {out}"

        self._run(work)

    # -- picking -----------------------------------------------------------
    def _choose(self, title, button, then, folders=False):
        chooser = FileChooserListView(path=_home(), multiselect=not folders,
                                      dirselect=folders)
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        pop = Popup(title=title, content=lay, size_hint=(0.94, 0.92))

        def use():
            picked = list(chooser.selection) or ([chooser.path] if folders else [])
            if picked:
                pop.dismiss()
                then(picked)

        lay.add_widget(_row(_button(button, use), _button("Cancel", pop.dismiss)))
        pop.open()

    def pick_files(self):
        self._choose("Pick files (tap several)", "Add these", self.add)

    def pick_folder(self):
        self._choose("Open the folder to add", "Add this folder", self.add, folders=True)

    def pick_join(self):
        self._choose("Open the folder holding the volumes", "Join this folder",
                     lambda picked: self.join(picked[0]), folders=True)
