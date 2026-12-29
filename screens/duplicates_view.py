# screens/duplicates_view.py - the Duplicates tab of Disk Space: one button to search,
# groups of identical files to tick, and "Move ticked to trash". Logic:
# core/duplicates_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner

from core import duplicates_core as dups
from core import theme
from core.file_inspect_core import human_size

GROUPS = 100                       # drawn at once, the most wasteful first
SIZES = {"Any size": 1, "Over 100 KB": 100_000, "Over 1 MB": 1_000_000,
         "Over 100 MB": 100_000_000}
TICKED = (0.45, 0.25, 0.25, 1)
PLAIN = (0.16, 0.16, 0.16, 1)
ANYWHERE, SAME_FOLDER = "Copies anywhere", "Same folder only"


def _row(h=40):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


def _button(text, on_release, **kw):
    b = Button(text=text, font_size=sp(12), **kw)
    b.bind(on_release=lambda *a: on_release())
    return b


class DuplicatesView(BoxLayout):
    def __init__(self, folder, say, **kw):
        """folder() -> the folder to search; say(text) -> the screen's status line."""
        super().__init__(orientation="vertical", spacing=dp(4), **kw)
        self.folder, self.say = folder, say
        self.result = None
        self.ticked = set()
        self.hidden = False
        self.programs = False
        self._busy = self._cancel = False
        self._rows = {}

        top = _row()
        self.find_btn = _button("Find duplicates", self.toggle_search,
                                background_color=(0.2, 0.55, 0.2, 1))
        top.add_widget(self.find_btn)
        self.smallest = Spinner(text="Any size", values=list(SIZES), size_hint_x=None,
                            width=dp(112), font_size=sp(12))
        top.add_widget(self.smallest)
        self.hidden_btn = _button("Hidden: off", self._flip_hidden, size_hint_x=None,
                                  width=dp(96))
        top.add_widget(self.hidden_btn)
        self.add_widget(top)

        options = _row(36)
        self.where = Spinner(text=ANYWHERE, values=[ANYWHERE, SAME_FOLDER], font_size=sp(12))
        self.where.bind(text=lambda *a: self._changed())
        options.add_widget(self.where)
        self.programs_btn = _button("Program folders: skipped", self._flip_programs)
        options.add_widget(self.programs_btn)
        self.add_widget(options)

        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        scroller = ScrollView(do_scroll_x=False, bar_width=dp(8),
                              scroll_type=["bars", "content"])
        scroller.add_widget(self.list_box)
        self.add_widget(scroller)

        bottom = _row(42)
        bottom.add_widget(_button("Tick the extra copies", self.tick_spares))
        bottom.add_widget(_button("Untick all", self.untick))
        self.trash_btn = _button("Move ticked to trash", self.ask_remove, disabled=True)
        bottom.add_widget(self.trash_btn)
        self.add_widget(bottom)
        self._note("Finds files with exactly the same contents, whatever their names. "
                   "Nothing is removed until you tick files and confirm.\n\n"
                   "Choose \"Same folder only\" when copies in other folders are there on "
                   "purpose, like a song that is also in a playlist's folder.")

    # ── searching ───────────────────────────────────────────────────────
    def _flip_hidden(self):
        self.hidden = not self.hidden
        self.hidden_btn.text = "Hidden: on" if self.hidden else "Hidden: off"
        self._changed()

    def _flip_programs(self):
        self.programs = not self.programs
        self.programs_btn.text = ("Program folders: searched" if self.programs
                                  else "Program folders: skipped")
        self._changed()

    def _changed(self):
        if self.result and not self._busy:
            self.say("Press Find duplicates again to search with the new choice.")

    def report(self):
        return dups.report(self.result) if self.result else ""

    def toggle_search(self):
        if self._busy:
            self._cancel = True
            self.say("Stopping...")
            return
        folder = os.path.expanduser(self.folder().strip().strip('"'))
        if not os.path.isdir(folder):
            self.say("Choose a folder first.")
            return
        self._busy, self._cancel = True, False
        self.find_btn.text = "Stop"
        self.result, self.ticked = None, set()
        self._show()
        hidden, at_least = self.hidden, SIZES[self.smallest.text]
        same, programs = self.where.text == SAME_FOLDER, self.programs

        def progress(text):
            Clock.schedule_once(lambda dt: self.say(text))

        def run():
            res = err = None
            try:
                res = dups.find(folder, hidden=hidden, min_size=at_least, progress=progress,
                                cancelled=lambda: self._cancel, same_folder=same,
                                programs=programs)
            except Exception as e:                  # never crash the app
                err = str(e) or "The search failed."
            Clock.schedule_once(lambda dt: self._done(res, err))

        threading.Thread(target=run, daemon=True).start()

    def _done(self, res, err):
        self._busy = False
        self.find_btn.text = "Find duplicates"
        if err:
            self.say(err)
            return
        self.result = res
        notes = {"cancelled": " Stopped early: there may be more.",
                 "limit": " Too many files; only part was searched."}.get(res.stopped, "")
        if res.programs:
            notes += (f" Left out {res.programs:,} program folder"
                      f"{'s' if res.programs != 1 else ''}.")
        if res.errors:
            notes += f" {res.errors} item(s) couldn't be read."
        self.say((f"{len(res.groups):,} set{'s' if len(res.groups) != 1 else ''} of identical files, {human_size(res.wasted)} "
                  f"in extra copies." if res.groups else "No duplicates found.") + notes)
        self._show()

    # ── the list ────────────────────────────────────────────────────────
    def _note(self, text):
        lbl = Label(text=text, font_size=sp(11), color=theme.MUTED, size_hint_y=None,
                    halign="left", valign="top")
        lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                 texture_size=lambda w, v: setattr(w, "height", v[1] + dp(8)))
        self.list_box.add_widget(lbl)

    def _show(self):
        self.list_box.clear_widgets()
        self._rows = {}
        self._count()
        if not self.result:
            return
        for size, paths in self.result.groups[:GROUPS]:
            head = Label(text=f"{len(paths)} copies, {human_size(size)} each",
                         font_size=sp(12), color=theme.ACCENT, size_hint_y=None,
                         height=dp(26), halign="left", valign="bottom")
            head.bind(size=lambda w, v: setattr(w, "text_size", v))
            self.list_box.add_widget(head)
            for path in paths:
                b = Button(font_size=sp(11), size_hint_y=None, height=dp(36), halign="left",
                           valign="middle", shorten=True, shorten_from="left",
                           background_normal="")
                b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(12), v[1])),
                       on_release=lambda i, p=path: self.tick(p))
                self._rows[path] = b
                self.list_box.add_widget(b)
                self._paint(path)
        more = len(self.result.groups) - GROUPS
        if more > 0:
            self._note(f"{more:,} more sets with less to gain. Remove some and search again "
                       "to see them.")

    def _paint(self, path):
        b = self._rows[path]
        on = path in self.ticked
        b.text = ("[x]  " if on else "[  ]  ") + os.path.relpath(path, self.result.root)
        b.background_color = TICKED if on else PLAIN

    def tick(self, path):
        self.ticked.symmetric_difference_update([path])
        self._paint(path)
        self._count()

    def tick_spares(self):
        if not self.result:
            return
        for group in self.result.groups[:GROUPS]:          # only what is on screen
            self.ticked.difference_update(group[1])
            self.ticked.update(dups.spare_copies(group))
        for path in self._rows:
            self._paint(path)
        self._count()

    def untick(self):
        self.ticked.clear()
        for path in self._rows:
            self._paint(path)
        self._count()

    def _count(self):
        size = sum(self.result.seen[p][0] for p in self.ticked) if self.ticked else 0
        self.trash_btn.disabled = not self.ticked
        self.trash_btn.text = (f"Trash {len(self.ticked)} ({human_size(size)})"
                               if self.ticked else "Move ticked to trash")

    # ── removing ────────────────────────────────────────────────────────
    def ask_remove(self):
        if not self.ticked or self._busy:
            return None
        text = (f"Move {len(self.ticked)} file(s) to the trash?\n\nOne copy of each stays. "
                f"Where there is no trash, they are moved into the folder "
                f"\"{dups.SET_ASIDE}\" instead. Copies inside a program's or project's "
                "folder may be needed there.")
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        lbl = Label(text=text, font_size=sp(13), halign="center", valign="middle")
        lbl.bind(size=lambda w, v: setattr(w, "text_size", v))
        box.add_widget(lbl)
        row = _row(46)
        pop = Popup(title="Remove duplicates", content=box, size_hint=(0.88, None),
                    height=dp(300))
        row.add_widget(_button("Cancel", pop.dismiss))
        row.add_widget(_button("Move to trash", lambda: (pop.dismiss(), self.remove()),
                               background_color=(0.7, 0.3, 0.3, 1)))
        box.add_widget(row)
        pop.open()
        return pop

    def remove(self):
        result, ticked = self.result, set(self.ticked)
        self._busy = True
        self.say("Removing...")

        def run():
            try:
                done = dups.remove(result, ticked)
            except Exception as e:
                done = ([], 0, 0, [str(e)])
            Clock.schedule_once(lambda dt: self._removed(done))

        threading.Thread(target=run, daemon=True).start()

    def _removed(self, done):
        removed, freed, aside, left = done
        self._busy = False
        self.ticked = set()
        text = f"Removed {len(removed)} file(s), {human_size(freed)}."
        if aside:
            text += (f" {aside} went into \"{dups.SET_ASIDE}\": delete that folder to get "
                     "the space back.")
        if left:
            text += f" Left {len(left)}: {left[0]}."
        self.say(text)
        self._show()
