# screens/archive_screen.py - Archive Manager. Two jobs: Open (look inside a zip or tar
# and extract it) and Create (pack files and folders). The plain path needs one button;
# password, filter, other folders, formats and the damage check are under Advanced.
# The work is in core/archive_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recycleview import RecycleView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import archive_core as core
from core import integrity
from core import theme
from screens.scaffold import ToolScreen

ON, OFF = (0.2, 0.45, 0.75, 1), (0.25, 0.25, 0.25, 1)
GREEN = (0.2, 0.55, 0.2, 1)
NOTES = {"password": "  (password)", "link": "  (link, left out)",
         "device": "  (left out)", "unsafe path": "  (unsafe, left out)"}


def _row(h=40):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


def _button(text, action, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: action())
    return b


def _field(hint, **kw):
    return TextInput(multiline=False, font_size=sp(13), hint_text=hint,
                     size_hint_y=None, height=dp(40), **kw)


def _home():
    try:
        from core.android_storage import shared_storage_root
        return shared_storage_root() or os.path.expanduser("~")
    except Exception:
        return os.path.expanduser("~")


def _beside(path):
    """The folder of `path`; Downloads/Srboli when that is our hidden copy of a shared file."""
    folder = os.path.dirname(os.path.abspath(path))
    if folder.replace(os.sep, "/").endswith("cache/open_with"):
        from core.export_core import export_dir
        return os.path.join(export_dir(), "Srboli")
    return folder


class Row(Button):
    """One line of the list; tapping it calls the screen with its key."""

    def __init__(self, **kw):
        super().__init__(halign="left", valign="middle", shorten=True, shorten_from="center",
                         font_size=sp(12), background_normal="", **kw)
        self.key, self.tapped = None, None
        self.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(12), v[1])))

    def on_release(self):
        if self.tapped:
            self.tapped(self.key)


class Rows(RecycleView):
    def __init__(self, **kw):
        super().__init__(**kw)
        box = RecycleBoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(1),
                               default_size=(None, dp(32)), default_size_hint=(1, None))
        box.bind(minimum_height=box.setter("height"))
        self.add_widget(box)
        self.viewclass = Row


class ArchiveScreen(ToolScreen):
    title = "Archive Manager"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.mode, self.advanced = "open", False
        self.path, self.entries, self.picked = "", [], set()
        self.sources, self.made = [], ""
        self._busy, self._stop = False, False

        tabs = _row(38)
        self.mode_btns = {}
        for key, text in (("open", "Open an archive"), ("create", "Create an archive")):
            b = _button(text, lambda k=key: self.set_mode(k), background_normal="")
            self.mode_btns[key] = b
            tabs.add_widget(b)
        self.body.add_widget(tabs)

        # open
        self.open_row = _row()
        self.path_in = TextInput(multiline=False, font_size=sp(12),
                                 hint_text="a .zip or .tar file (or press Choose)")
        self.path_in.bind(on_text_validate=lambda *a: self.open_path(self.path_in.text))
        self.open_row.add_widget(self.path_in)
        self.open_row.add_widget(_button("Choose...", self.choose_archive,
                                         size_hint_x=None, width=dp(100)))
        self.filter_in = _field("show only names containing...")
        self.filter_in.bind(text=lambda *a: self.draw_list())
        self.password_in = _field("password, if the zip has one", password=True)
        self.out_in = _field("extract into (empty: next to the archive)")
        self.test_btn = _button("Test for damage", self.test, size_hint_y=None, height=dp(40))

        # create
        self.add_row = _row()
        self.add_row.add_widget(_button("Add files or a folder", self.choose_sources))
        self.add_row.add_widget(_button("Clear", self.clear, size_hint_x=None, width=dp(84)))
        self.name_in = _field("name of the new archive")
        self.kind_row = _row()
        self.kind_in = Spinner(text="zip", values=list(core.KINDS), font_size=sp(13))
        self.level_in = Spinner(text="normal", values=list(core.LEVELS), font_size=sp(13))
        self.kind_in.bind(text=lambda *a: self.draw_list())
        self.kind_row.add_widget(self.kind_in)
        self.kind_row.add_widget(self.level_in)
        self.save_in = _field("save into (empty: next to the first file)")

        self.settings = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        self.settings.bind(minimum_height=self.settings.setter("height"))
        self.body.add_widget(self.settings)
        self.list = Rows()
        self.body.add_widget(self.list)
        self.status = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                            height=dp(52), halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.go_row = _row(46)
        self.go_btn = _button("Extract all", self.go, background_color=GREEN)
        self.stop_btn = _button("Stop", lambda: setattr(self, "_stop", True),
                                size_hint_x=None, width=dp(80), disabled=True)
        self.go_row.add_widget(self.go_btn)
        self.go_row.add_widget(self.stop_btn)
        self.body.add_widget(self.go_row)
        self.more = _button("Advanced", self.toggle_advanced, size_hint_y=None, height=dp(36))
        self.body.add_widget(self.more)
        self.set_mode("open")

    # -- layout ------------------------------------------------------------
    def set_mode(self, mode):
        self.mode = mode
        for key, b in self.mode_btns.items():
            b.background_color = ON if key == mode else OFF
        self.status.text = ("Choose a zip or tar file to look inside." if mode == "open"
                            else "Add what should go in, then press Create.")
        self.arrange()

    def toggle_advanced(self):
        self.advanced = not self.advanced
        if not self.advanced:                      # hidden settings must not act
            self.filter_in.text = self.password_in.text = self.out_in.text = ""
            self.save_in.text, self.kind_in.text, self.level_in.text = "", "zip", "normal"
        self.arrange()

    def arrange(self):
        self.settings.clear_widgets()
        if self.mode == "open":
            rows = [self.open_row]
            if self.advanced:
                rows += [self.filter_in, self.password_in, self.out_in, self.test_btn]
        else:
            rows = [self.add_row, self.name_in]
            if self.advanced:
                rows += [self.kind_row, self.save_in]
        for w in rows:
            self.settings.add_widget(w)
        self.more.text = "Hide advanced" if self.advanced else "Advanced"
        self.draw_list()

    def shown(self):
        """The entries that pass the filter."""
        word = self.filter_in.text.strip().lower()
        return [e for e in self.entries if word in e["name"].lower()]

    def draw_list(self):
        if self.mode == "open":
            data = []
            for e in self.shown():
                mark = "[x] " if e["name"] in self.picked else ""
                size = "" if e["folder"] else f"   {core.size_text(e['size'])}"
                data.append({"text": mark + e["name"] + size + NOTES.get(e["note"], ""),
                             "key": e["name"], "tapped": self.pick,
                             "background_color": ON if mark else OFF})
            if self.picked:
                self.go_btn.text = f"Extract selected ({len(self.picked)})"
            elif self.filter_in.text.strip():
                self.go_btn.text = f"Extract shown ({len(data)})"
            else:
                self.go_btn.text = "Extract all"
        else:
            data = [{"text": ("[folder] " if os.path.isdir(p) else "") + p + "    (tap to remove)",
                     "key": p, "tapped": self.remove, "background_color": OFF}
                    for p in self.sources]
            self.go_btn.text = "Create " + self.kind_in.text
        self.list.data = data

    # -- choosing ----------------------------------------------------------
    def _chooser(self, title, button, use, **kw):
        chooser = FileChooserIconView(path=_home(), **kw)
        box = BoxLayout(orientation="vertical")
        box.add_widget(chooser)
        pop = Popup(title=title, content=box, size_hint=(0.94, 0.94))

        def done():
            if chooser.selection:
                pop.dismiss()
                use(list(chooser.selection))
        box.add_widget(_button(button, done, size_hint_y=None, height=dp(44)))
        pop.open()

    def choose_archive(self):
        self._chooser("Choose an archive", "Open this", lambda p: self.open_path(p[0]))

    def choose_sources(self):
        self._chooser("Pick files or folders", "Add them", self.add,
                      multiselect=True, dirselect=True)

    def open_path(self, path):
        """Show what is inside (also used by "Open with Srboli")."""
        if self.mode != "open":
            self.set_mode("open")
        path = path.strip()
        self.entries, self.picked, self.path = [], set(), ""
        self.path_in.text = path
        try:
            self.entries = core.list_entries(path)
        except core.ArchiveError as e:
            self.status.text = str(e)
        else:
            self.path = path
            files = [e for e in self.entries if not e["folder"]]
            self.status.text = (f"{len(files)} files, "
                                f"{core.size_text(sum(e['size'] for e in files))} when extracted. "
                                "Tap names to take only some.")
        self.draw_list()

    def pick(self, name):
        self.picked ^= {name}
        self.draw_list()

    def add(self, paths):
        if self.mode != "create":
            self.set_mode("create")
        for p in paths:
            if os.path.exists(p) and p not in self.sources:
                self.sources.append(p)
        if self.sources and not self.name_in.text:
            self.name_in.text = core.stem(self.sources[0].rstrip(os.sep))
        self.status.text = f"{len(self.sources)} added."
        self.draw_list()

    def remove(self, path):
        self.sources.remove(path)
        self.draw_list()

    def clear(self):
        self.sources, self.name_in.text = [], ""
        self.draw_list()

    # -- doing -------------------------------------------------------------
    def wanted(self):
        """Names to extract, or None for everything. A picked folder takes what is in it."""
        chosen = self.picked or ({e["name"] for e in self.shown()}
                                 if self.filter_in.text.strip() else None)
        if chosen is None:
            return None
        folders = tuple(e["name"].rstrip("/") + "/" for e in self.entries
                        if e["folder"] and e["name"] in chosen)
        return chosen | {e["name"] for e in self.entries if folders and e["name"].startswith(folders)}

    def go(self):
        if self._busy:
            return
        if self.mode == "open":
            if not self.path:
                self.status.text = "Open an archive first."
                return
            path, names, password = self.path, self.wanted(), self.password_in.text
            into = self.out_in.text.strip() or _beside(path)
            self._run("Extracting", lambda progress, stop: core.extract(
                path, os.path.expanduser(into), names, password, progress, stop), self._extracted)
        else:
            if not self.sources:
                self.status.text = "Add files or a folder first."
                return
            sources, name = list(self.sources), self.name_in.text
            kind, level = self.kind_in.text, self.level_in.text
            into = self.save_in.text.strip() or _beside(sources[0])
            self._run("Packing", lambda progress, stop: core.create(
                sources, os.path.expanduser(into), name, kind, level, progress, stop),
                self._created)

    def test(self):
        if self._busy or not self.path:
            return
        path = self.path

        def work(progress, stop):
            return integrity.check(path, stop)

        def done(result):
            state, why = result
            head = {integrity.OK: "Sound", integrity.DAMAGED: "DAMAGED"}.get(state, "Not tested")
            self.status.text = f"{head}. {why}"
        self._run("Reading it through", work, done)

    def _run(self, word, work, done):
        self._busy, self._stop = True, False
        self.go_btn.disabled, self.stop_btn.disabled = True, False
        self.status.text = f"{word}..."

        def progress(n, total):
            if n % 20 == 0:
                Clock.schedule_once(lambda dt: self._busy and setattr(
                    self.status, "text", f"{word}... {n} of {total}"))

        def run():
            try:
                result, error = work(progress, lambda: self._stop), ""
            except core.ArchiveError as e:
                result, error = None, str(e)
            except Exception as e:
                result, error = None, f"It failed: {e}"
            Clock.schedule_once(lambda dt: self._finished(done, result, error))

        threading.Thread(target=run, daemon=True).start()

    def _finished(self, done, result, error):
        self._busy = False
        self.go_btn.disabled, self.stop_btn.disabled = False, True
        if error:
            self.status.text = error
        else:
            done(result)

    def _extracted(self, result):
        folder, written, skipped = result
        self.made = folder
        text = f"{'Stopped after' if self._stop else 'Extracted'} {written} files to {folder}"
        if skipped:
            name, why = skipped[0]
            text += f"\nLeft out {len(skipped)}, for example {name}: {why}"
        self.status.text = text

    def _created(self, result):
        path, count = result
        if not path:
            self.status.text = "Stopped. Nothing was saved."
            return
        self.made = path
        self.status.text = (f"Packed {count} files into {path} "
                            f"({core.size_text(os.path.getsize(path))})")
