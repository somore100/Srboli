# screens/disk_space_screen.py - Disk Space: where did the space go?
# Pick a folder (or a whole drive), scan it once, then look at three tabs:
# Folders (as a tree, bars, columns or a map), Largest files, By kind, and Duplicates
# (the one tab that can remove anything: ticked copies, to the trash, after asking).
# Logic: core/disk_usage_core.py, core/duplicates_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import threading

from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import disk_usage_core as core
from core import theme
from core.file_inspect_core import human_size
from screens import disk_views
from screens.duplicates_view import DuplicatesView
from screens.scaffold import ToolScreen

TABS = [("folders", "Folders"), ("files", "Largest files"), ("types", "By kind"),
        ("dups", "Duplicates")]
ON = (0.2, 0.45, 0.75, 1)
OFF = (0.25, 0.25, 0.25, 1)
GREEN = (0.2, 0.55, 0.2, 1)
VIEWS = [("tree", "Tree"), ("bars", "Bars"), ("columns", "Columns"), ("map", "Map")]
MONO = "RobotoMono-Regular"


def _row(h=40):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


class DiskSpaceScreen(ToolScreen):
    title = "Disk Space"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.tab = "folders"
        self.view = "tree"
        self.at = None                 # the folder the bars / columns / map show
        self.result = None
        self.expanded = set()          # paths of the folders opened in the tree
        self._cancel = False
        self._busy = False
        root = self.body

        r = _row()
        self.path_in = TextInput(multiline=False, font_size=sp(12),
                                 hint_text="folder or drive to look at")
        self.path_in.bind(on_text_validate=lambda *a: self.start(self.path_in.text))
        r.add_widget(self.path_in)
        pick = Button(text="Choose...", size_hint_x=None, width=dp(96), font_size=sp(12))
        pick.bind(on_release=lambda *a: self.choose())
        r.add_widget(pick)
        self.scan_btn = Button(text="Scan", size_hint_x=None, width=dp(76),
                               font_size=sp(12), background_color=GREEN)
        self.scan_btn.bind(on_release=lambda *a: self._scan_or_stop())
        r.add_widget(self.scan_btn)
        root.add_widget(r)

        self.summary = Label(text="", font_size=sp(12), size_hint_y=None, height=dp(40),
                             halign="left", valign="middle")
        self.summary.bind(size=lambda w, v: setattr(w, "text_size", v))
        root.add_widget(self.summary)

        tabs = _row(38)
        self.tab_btns = {}
        for key, label in TABS:
            b = Button(text=label, font_size=sp(12), background_normal="",
                       background_color=OFF)
            b.bind(on_release=lambda i, k=key: self.show_tab(k))
            self.tab_btns[key] = b
            tabs.add_widget(b)
        root.add_widget(tabs)

        self.view_row = _row(32)
        self.view_btns = {}
        for key, label in VIEWS:
            b = Button(text=label, font_size=sp(11), background_normal="",
                       background_color=OFF)
            b.bind(on_release=lambda i, k=key: self.show_view(k))
            self.view_btns[key] = b
            self.view_row.add_widget(b)
        root.add_widget(self.view_row)

        self.nav = _row(36)
        for text, fn in (("Open the big ones", lambda: self.open_big()),
                         ("Open all", lambda: self.open_all()),
                         ("Close all", lambda: self.close_all())):
            b = Button(text=text, font_size=sp(11))
            b.bind(on_release=lambda i, f=fn: f())
            self.nav.add_widget(b)
        root.add_widget(self.nav)

        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.scroller = ScrollView(do_scroll_x=False, bar_width=dp(8),
                                   scroll_type=["bars", "content"])
        self.scroller.add_widget(self.list_box)
        self.holder = BoxLayout()
        self.holder.add_widget(self.scroller)
        root.add_widget(self.holder)

        # shown instead of the tree's buttons in the other views
        self.where = _row(36)
        self.up_btn = Button(text="Up", size_hint_x=None, width=dp(60), font_size=sp(12))
        self.up_btn.bind(on_release=lambda *a: self.go_up())
        self.where_lbl = Label(font_size=sp(11), halign="left", valign="middle",
                               shorten=True, shorten_from="left")
        self.where_lbl.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.where.add_widget(self.up_btn)
        self.where.add_widget(self.where_lbl)
        root.add_widget(self.where, index=root.children.index(self.holder) + 1)

        self.status = Label(text="Choose a folder and press Scan. Scanning changes nothing.",
                            font_size=sp(11), color=theme.MUTED, size_hint_y=None,
                            height=dp(34), halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.status.bind(on_touch_down=self._tap_status)
        root.add_widget(self.status)
        self.dups = DuplicatesView(lambda: self.path_in.text,
                                   lambda text: setattr(self.status, "text", text))

        r = self.copy_row = _row(40)
        cp = Button(text="Copy report", font_size=sp(12))
        cp.bind(on_release=lambda *a: self.copy())
        r.add_widget(cp)
        root.add_widget(r)
        self.show_tab("folders")

    # ── choosing and scanning ───────────────────────────────────────────
    def send_out(self):
        return {"folder": self.path_in.text}

    def choose(self):
        start = self.path_in.text if os.path.isdir(self.path_in.text) else os.path.expanduser("~")
        try:
            from core.android_storage import shared_storage_root
            if not os.path.isdir(self.path_in.text):
                start = shared_storage_root() or start
        except Exception:
            pass
        chooser = FileChooserIconView(path=start, dirselect=True)
        use = Button(text="Scan this folder", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title="Choose a folder", content=lay, size_hint=(0.92, 0.92))

        def _use(*a):
            folder = chooser.selection[0] if chooser.selection else chooser.path
            if os.path.isfile(folder):
                folder = os.path.dirname(folder)
            pop.dismiss()
            self.start(folder)

        use.bind(on_release=_use)
        pop.open()

    def _scan_or_stop(self):
        if self._busy:
            self._cancel = True
            self.status.text = "Stopping..."
        else:
            self.start(self.path_in.text)

    def start(self, folder):
        if self._busy:
            return
        folder = os.path.expanduser(folder.strip().strip('"'))
        if not os.path.isdir(folder):
            self.status.text = "That isn't a folder."
            return
        self.path_in.text = folder
        self._busy, self._cancel = True, False
        self.scan_btn.text = "Stop"
        self.scan_btn.background_color = (0.7, 0.3, 0.3, 1)
        self.result = None
        self.expanded = set()
        self.summary.text = "Scanning..."
        self.show_tab(self.tab)

        def progress(files, size):
            Clock.schedule_once(lambda dt: setattr(
                self.status, "text", f"Counted {files:,} files so far, {human_size(size)}..."))

        def run():
            res = err = None
            try:
                res = core.scan(folder, progress=progress,
                                cancelled=lambda: self._cancel)
            except Exception as e:                   # never crash the app
                err = str(e) or "The scan failed."
            Clock.schedule_once(lambda dt: self._done(res, err))

        threading.Thread(target=run, daemon=True).start()

    def _done(self, res, err):
        self._busy = False
        self.scan_btn.text = "Scan"
        self.scan_btn.background_color = GREEN
        if err:
            self.summary.text = ""
            self.status.text = err
            return
        self.result = res
        self.at = res.root
        self.expanded = core.big_paths(res.root)
        r = res
        disk = (f"   Disk: {human_size(r.free)} free of {human_size(r.disk_total)}"
                if r.free is not None else "")
        self.summary.text = f"{human_size(r.total)} in {r.files:,} files{disk}"
        notes = []
        if r.stopped == "cancelled":
            notes.append("Stopped early, so these numbers are partial.")
        elif r.stopped == "limit":
            notes.append("Too many files; the numbers are partial.")
        if r.errors:
            notes.append(f"{r.errors} item(s) couldn't be read. Tap here to see which.")
        self.status.text = " ".join(notes) or "Done. Tap a folder to look inside."
        self.show_tab(self.tab)

    def _tap_status(self, label, touch):
        if "Tap here to see which" in label.text and label.collide_point(*touch.pos):
            self.show_unread()
            return True
        return False

    def show_unread(self):
        r = self.result
        if not r or not r.unread:
            return None
        more = r.errors - len(r.unread)
        text = ("Usually these belong to the system or to another program, and your "
                "user is not allowed to look inside. Their size is not counted.\n\n"
                + "\n".join(r.unread) + (f"\n...and {more} more" if more else ""))
        lab = Label(text=text, font_size=sp(12), size_hint_y=None, halign="left", valign="top")
        lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                 texture_size=lambda w, v: setattr(w, "height", v[1] + dp(10)))
        sv = ScrollView()
        sv.add_widget(lab)
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(sv)
        r2 = _row(44)
        copy = Button(text="Copy list")
        copy.bind(on_release=lambda *a: Clipboard.copy("\n".join(r.unread)))
        close = Button(text="Close")
        r2.add_widget(copy)
        r2.add_widget(close)
        box.add_widget(r2)
        pop = Popup(title="Couldn't be read", content=box, size_hint=(0.92, 0.8))
        close.bind(on_release=pop.dismiss)
        pop.open()
        return pop

    # ── tabs ────────────────────────────────────────────────────────────
    def show_tab(self, key):
        self.tab = key
        for k, b in self.tab_btns.items():
            b.background_color = ON if k == key else OFF
        folders = key == "folders"
        for row, shown, height in ((self.view_row, folders, 32),
                                   (self.nav, folders and self.view == "tree", 36),
                                   (self.where, folders and self.view != "tree", 36)):
            row.opacity = 1 if shown else 0
            row.disabled = not shown
            row.size_hint_y = None
            row.height = dp(height) if shown else 0
        for k, b in self.view_btns.items():
            b.background_color = ON if k == self.view else OFF
        self.list_box.clear_widgets()
        self.holder.clear_widgets()
        if key == "dups":                    # has its own search; no scan needed
            self.holder.add_widget(self.dups)
            return
        self.holder.add_widget(self.scroller)
        if not self.result:
            return
        if folders and self.view != "tree":
            return self._show_picture()
        {"folders": self._show_folders, "files": self._show_files,
         "types": self._show_types}[key]()

    def show_view(self, key):
        self.view = key
        self.show_tab("folders")

    def _show_picture(self):
        node = self.at
        entries = core.items(node)
        self.up_btn.disabled = node.parent is None
        self.where_lbl.text = f"{node.path}   {human_size(node.size)}"
        self.scroller.scroll_y = 1
        if not entries:
            return self._line("(empty)")
        if self.view == "bars":
            for item in entries[:100]:
                self.list_box.add_widget(disk_views.BarRow(item, entries[0][1], self.pick))
            return
        self.holder.clear_widgets()
        self.holder.add_widget(disk_views.Columns(entries, self.pick) if self.view == "columns"
                               else disk_views.TreeMap(node, self.pick))

    def pick(self, item):
        """A tap on a bar, column or rectangle: go into a folder, or show a file's path."""
        _label, size, kind, node, path = item
        if node is not None and (node.children or node.own):
            self.at = node
            self.show_tab("folders")
        elif kind == "rest":
            self.status.text = f"Smaller files in {path}"
        else:
            self._say_path(path)
            self.status.text += f"  {human_size(size)}"

    def go_up(self):
        if self.at is not None and self.at.parent is not None:
            self.at = self.at.parent
            self.show_tab("folders")

    def _line(self, text, on_tap=None, h=34, meter=None):
        b = Button(text=text, font_size=sp(11), font_name=MONO, halign="left",
                   valign="middle", size_hint_y=None, height=dp(h),
                   background_normal="", background_color=(0.16, 0.16, 0.16, 1)
                   if on_tap else (0.12, 0.12, 0.12, 1), shorten=True, shorten_from="right")
        b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(10), v[1])))
        if on_tap:
            b.bind(on_release=lambda *a: on_tap())
        else:
            b.disabled_color = b.color
            b.disabled = True
        if meter:
            self._meter(b, *meter)
        self.list_box.add_widget(b)

    def _meter(self, row, column, chars, share):
        """A real bar over the blank stretch of a row: `chars` characters from `column`."""
        probe = CoreLabel(font_size=sp(11), font_name=MONO)
        char = probe.get_extents("0" * 20)[0] / 20.0

        def draw(*a):
            x = row.x + dp(5) + column * char
            y, w, h = row.center_y - dp(4), chars * char, dp(8)
            row.canvas.after.clear()
            with row.canvas.after:
                Color(0.30, 0.31, 0.35, 1)
                RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(4)])
                if share > 0:
                    Color(0.30, 0.62, 0.95, 1)
                    RoundedRectangle(pos=(x, y), size=(max(h, w * min(1, share)), h), radius=[dp(4)])

        row.bind(pos=draw, size=draw)
        row.meter = share

    def _show_folders(self):
        lines = core.flatten(self.result.root, self.expanded)
        if not lines:
            self._line("(empty)")
        for depth, label, size, share, node, kind in lines:
            if node is not None and node.children:
                mark = "[-]" if node.path in self.expanded else "[+]"
            else:
                mark = "   "
            head = (f"{'  ' * min(depth, 8)}{mark} {human_size(size):>9} "
                    f"{share * 100:3.0f}% ")
            self._line(head + " " * 9 + label, (lambda n=node: self.toggle(n))
                       if node is not None and node.children else None,
                       meter=(len(head), 8, share))

    def toggle(self, node):
        if node.path in self.expanded:
            self.expanded.discard(node.path)
        else:
            self.expanded.add(node.path)
        self.show_tab("folders")

    def open_big(self):
        if self.result:
            self.expanded = core.big_paths(self.result.root)
            self.show_tab("folders")

    def open_all(self):
        if not self.result:
            return
        stack, found = [self.result.root], set()
        while stack:
            n = stack.pop()
            if n.children:
                found.add(n.path)
                stack.extend(n.children)
        self.expanded = found
        self.show_tab("folders")

    def close_all(self):
        self.expanded = set()
        self.show_tab("folders")

    def _show_files(self):
        if not self.result.largest:
            self._line("(no files)")
        base = self.result.root.path
        for size, path in self.result.largest:
            rel = os.path.relpath(path, base)
            self._line(f"{human_size(size):>10}  {rel}",
                       lambda p=path: self._say_path(p))

    def _say_path(self, path):
        self.status.text = path
        Clipboard.copy(path)
        self.status.text = path + "   (path copied)"

    def _show_types(self):
        for kind, size, count, share in core.type_rows(self.result):
            head = f"{human_size(size):>10} {share * 100:4.0f}% "
            self._line(f"{head}{' ' * 11}{kind} ({count:,} files)", meter=(len(head), 10, share))

    def copy(self):
        if self.tab == "dups":                         # its own list, not the scan's
            text = self.dups.report()
            if text:
                Clipboard.copy(text)
            self.status.text = "Report copied." if text else "Search for duplicates first."
            return
        if self.result:
            Clipboard.copy(core.report(self.result))
            self.status.text = "Report copied."
