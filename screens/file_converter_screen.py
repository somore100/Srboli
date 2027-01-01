# screens/file_converter_screen.py
#
# File Converter UI, three tabs: Convert (below), PDF (merge / split, screens/pdf_tools_screen.py)
# and Base64 (screens/image_text_screen.py). The conversions themselves live in core/converter_core.py
# (Kivy-free and unit-tested); this file is only the screen.
#
#   images   : png jpg webp bmp gif tiff ico pdf          (works everywhere)
#   documents: txt md html docx pdf csv tsv json           (works everywhere)
#   audio/video: mp3 wav ogg flac m4a opus, mp4 webm mkv gif ...
#                needs ffmpeg -> desktop only; on Android the screen says so
#
# Batch: add several files (or a whole folder). Files are GROUPED by kind
# (images / video / audio / documents) and every group has its own "Convert
# to" choice, so a mixed batch never asks for something impossible like
# image -> mp3. Groups left on "-" are simply not converted.
# Originals are never touched; outputs never overwrite anything.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import json
import threading

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.slider import Slider
from kivy.uix.progressbar import ProgressBar
from kivy.uix.popup import Popup
from kivy.uix.filechooser import FileChooserIconView
from kivy.metrics import dp, sp
from kivy.clock import Clock

import app_data
from core.jsonio import read_json, write_json_atomic
import core.converter_core as cc
from core import svg_core
from core.android_storage import friendly, shared_storage_root
from screens.send_to import SendButton
from core import format_picker
from core.sliders import typable


def _human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0


# on a phone each kind goes where its apps look: Gallery, the music player, My Files
PHONE_DIRS = {"image": "Pictures", "video": "Movies", "audio": "Music", "doc": "Documents",
              "svg": "Pictures"}


def _on_phone():
    return "ANDROID_ARGUMENT" in os.environ


def phone_dir(target):
    kind = cc.kind_of("x." + target) or "doc"
    if target == "pdf":
        kind = "doc"
    return os.path.join(shared_storage_root(), PHONE_DIRS[kind], "Srboli converted")


class FormatButton(Button):
    """A group's "convert to": shows the choice and opens the sorted list."""

    def __init__(self, kind, value, values, **kw):
        super().__init__(text=value.upper() if value != "-" else "Choose format", **kw)
        self.kind, self.values = kind, tuple(values)    # what can be chosen here


def _default_out_dir():
    if _on_phone():
        return ""                      # by kind, see phone_dir()
    base = shared_storage_root()
    for name in ("Download", "Downloads"):
        p = os.path.join(base, name)
        if os.path.isdir(p):
            return os.path.join(p, "Srboli converted")
    return os.path.join(base, "Srboli converted")


class FileConverterScreen(Screen):

    def __init__(self, **kw):
        super().__init__(**kw)
        svg_core.prepare()
        self._files = []
        self._targets = {}            # kind -> chosen target ("-" = skip)
        self._out_dir = self._load_out_dir()
        self._running = False
        self._cancel = threading.Event()

        root = BoxLayout(orientation="vertical", padding=dp(6),
                         spacing=dp(5))

        # -- add / clear ---------------------------------------------------
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
        for text, cb in (("Add files", self._pick_files),
                         ("Add folder", self._pick_folder),
                         ("Clear", self._clear)):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda inst, f=cb: f())
            row.add_widget(b)
        root.add_widget(row)

        # -- file list -------------------------------------------------------
        self._count_lbl = Label(text="", font_size=sp(12), size_hint_y=None,
                                height=dp(22), halign="left", valign="middle",
                                color=(0.7, 0.9, 1, 1))
        self._count_lbl.bind(size=self._fit_text)
        root.add_widget(self._count_lbl)
        sv = ScrollView(bar_width=dp(4))
        self._list = GridLayout(cols=1, size_hint_y=None, spacing=dp(2))
        self._list.bind(minimum_height=self._list.setter("height"))
        sv.add_widget(self._list)
        root.add_widget(sv)

        # -- options (images only; shown when an image group has a target) ------
        self._opts = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self._q_lbl = Label(text="Quality 90", font_size=sp(12),
                            size_hint_x=None, width=dp(84))
        self._quality = Slider(min=10, max=100, value=90, step=1)
        self._quality.bind(value=lambda i, v: setattr(
            self._q_lbl, "text", f"Quality {int(v)}"))
        typable(self._q_lbl, self._quality, "Quality")
        self._maxside = TextInput(
            multiline=False, hint_text="max px", input_filter="int",
            font_size=sp(13), size_hint_x=None, width=dp(80),
            foreground_color=(1, 1, 1, 1), hint_text_color=(.6, .6, .6, 1),
            background_color=(.12, .12, .12, 1), cursor_color=(.4, .75, 1, 1),
            padding=(dp(8), dp(10)))
        for w in (self._q_lbl, self._quality, self._maxside):
            self._opts.add_widget(w)
        root.add_widget(self._opts)

        # -- output folder ----------------------------------------------------
        orow = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self._out_lbl = Label(text="", font_size=sp(11), halign="left",
                              valign="middle", shorten=True,
                              shorten_from="left")
        self._out_lbl.bind(size=self._fit_text)
        ob = Button(text="Output folder", font_size=sp(12), size_hint_x=None,
                    width=dp(112))
        ob.bind(on_release=lambda *a: self._pick_out_dir())
        orow.add_widget(self._out_lbl)
        orow.add_widget(ob)
        root.add_widget(orow)

        # -- convert / cancel + progress ----------------------------------------
        crow = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self._go = Button(text="Convert", font_size=sp(15), disabled=True)
        self._go.bind(on_release=lambda *a: self._start())
        self._stop = Button(text="Cancel", font_size=sp(13), size_hint_x=None,
                            width=dp(86), disabled=True)
        self._stop.bind(on_release=lambda *a: self._cancel.set())
        crow.add_widget(self._go)
        crow.add_widget(self._stop)
        root.add_widget(crow)

        self._bar = ProgressBar(max=100, value=0, size_hint_y=None,
                                height=dp(8))
        root.add_widget(self._bar)
        self._status = Label(text="", font_size=sp(12), size_hint_y=None,
                             height=dp(20), halign="left", valign="middle")
        self._status.bind(size=self._fit_text)
        root.add_widget(self._status)

        rsv = ScrollView(size_hint_y=None, height=dp(110), bar_width=dp(4))
        self._results = Label(text="", font_size=sp(11), size_hint_y=None,
                              halign="left", valign="top",
                              color=(0.85, 0.85, 0.85, 1))
        self._results.bind(
            width=lambda i, w: setattr(i, "text_size", (w, None)),
            texture_size=lambda i, ts: setattr(i, "height", ts[1]))
        rsv.add_widget(self._results)
        root.add_widget(rsv)
        self._made = []                         # what the last run wrote
        self._send = SendButton(self, "converter")
        root.add_widget(self._send)

        # -- tabs: Convert | PDF | Base64 (the last two are built when first opened)
        self._convert_panel = root
        self._panels = {"convert": root}
        outer = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(5))
        tabs = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self._tab_btns = {}
        for key, label in (("convert", "Convert"), ("pdf", "PDF merge / split"),
                           ("base64", "Base64")):
            b = Button(text=label, font_size=sp(13), background_normal="")
            b.bind(on_release=lambda i, k=key: self.show_tab(k))
            tabs.add_widget(b)
            self._tab_btns[key] = b
        outer.add_widget(tabs)
        self._holder = BoxLayout()
        outer.add_widget(self._holder)
        back = Button(text="< Back", size_hint_y=None, height=dp(44))
        back.bind(on_release=lambda *a: setattr(
            self.manager, "current", "dashboard"))
        outer.add_widget(back)
        self.add_widget(outer)

        self._refresh()
        self.show_tab("convert")

    def show_tab(self, key):
        """Convert, PDF or Base64. The PDF and Base64 panels are created on first use."""
        if key not in self._panels:
            if key == "pdf":
                from screens.pdf_tools_screen import PDFToolsPanel
                self._panels[key] = PDFToolsPanel()
            else:
                from screens.image_text_screen import Base64Panel
                self._panels[key] = Base64Panel()
        self.tab = key
        for k, b in self._tab_btns.items():
            b.background_color = (0.2, 0.45, 0.75, 1) if k == key else (0.25, 0.25, 0.25, 1)
        self._holder.clear_widgets()
        self._holder.add_widget(self._panels[key])

    @staticmethod
    def _fit_text(inst, size):
        inst.text_size = (size[0], size[1] if inst.height else None)

    # ── persistence ───────────────────────────────────────────────────────
    def _settings_path(self):
        return os.path.join(app_data.subdir("converter"), "settings.json")

    def _load_out_dir(self):
        data = read_json(self._settings_path(), {})
        p = data.get("out_dir") if isinstance(data, dict) else None
        if p:
            return p
        return _default_out_dir()

    def _save_out_dir(self):
        try:
            write_json_atomic(self._settings_path(), {"out_dir": self._out_dir})
        except OSError:
            pass

    # ── file list ─────────────────────────────────────────────────────────
    def _add_paths(self, paths):
        have = set(self._files)
        added = skipped = 0
        for p in paths:
            if p in have or not os.path.isfile(p):
                continue
            if cc.kind_of(p):
                self._files.append(p)
                have.add(p)
                added += 1
            else:
                skipped += 1
        self._refresh()
        if skipped:
            self._status.text = f"Skipped {skipped} unsupported file(s)."

    def add_path(self, path):
        """A file handed over by "Open with": it joins the list on the Convert tab."""
        self.show_tab("convert")
        self._add_paths([path])

    def _clear(self):
        if self._running:
            return
        self._files = []
        self._results.text = ""
        self._bar.value = 0
        self._status.text = ""
        self._refresh()

    def _remove(self, path):
        if not self._running and path in self._files:
            self._files.remove(path)
            self._refresh()

    KIND_ORDER = ("image", "svg", "video", "audio", "doc")

    def _files_of(self, kind):
        return [p for p in self._files if cc.kind_of(p) == kind]

    def _group_targets(self, kind):
        """Targets that make sense for at least one file of this kind."""
        files = self._files_of(kind)
        return [t for t in cc.TARGETS[kind]
                if any(t in cc.targets_for(p) for p in files)]

    def _group_usable(self, kind):
        """(targets that work here, why the others don't or None)."""
        files = self._files_of(kind)
        usable, why = [], None
        for t in self._group_targets(kind):
            reason = cc.unavailable_reason(files[0], t)
            if reason:
                why = reason
            else:
                usable.append(t)
        return usable, why

    def _refresh(self):
        self._list.clear_widgets()
        counts = {k: len(self._files_of(k)) for k in self.KIND_ORDER}
        for kind in self.KIND_ORDER:
            files = self._files_of(kind)
            if not files:
                self._targets.pop(kind, None)
                continue
            usable, problem = self._group_usable(kind)
            values = ["-"] + usable
            if self._targets.get(kind) not in values:
                self._targets[kind] = "-"
            head = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
            title = Label(text=f"[b]{cc.KIND_LABEL[kind]}[/b] ({len(files)})",
                          markup=True, font_size=sp(14), halign="left",
                          valign="middle", size_hint_x=None, width=dp(128),
                          color=(0.7, 0.9, 1, 1))
            title.bind(size=lambda i, sz: setattr(i, "text_size", sz))
            picker = FormatButton(kind, self._targets[kind], values, font_size=sp(14),
                                  disabled=not usable)
            picker.bind(on_release=lambda w, k=kind, u=usable: self._choose_format(w, k, u))
            head.add_widget(title)
            head.add_widget(Label(text="convert to", font_size=sp(11),
                                  size_hint_x=None, width=dp(64),
                                  color=(0.6, 0.6, 0.6, 1)))
            head.add_widget(picker)
            self._list.add_widget(head)
            if problem:
                note = Label(text=problem, font_size=sp(11), halign="left",
                             valign="top", size_hint_y=None, height=dp(48),
                             color=(1, 0.65, 0.4, 1))
                note.bind(size=lambda i, sz: setattr(i, "text_size",
                                                     (sz[0], None)))
                self._list.add_widget(note)
            for p in files:
                row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4))
                try:
                    size = _human(os.path.getsize(p))
                except OSError:
                    size = "?"
                lbl = Label(text=f"{os.path.basename(p)}   [{size}]",
                            font_size=sp(12), halign="left", valign="middle",
                            shorten=True, shorten_from="right")
                lbl.bind(size=lambda i, s_: setattr(i, "text_size", s_))
                x = Button(text="X", font_size=sp(12), size_hint_x=None,
                           width=dp(40))
                x.bind(on_release=lambda inst, pp=p: self._remove(pp))
                row.add_widget(lbl)
                row.add_widget(x)
                self._list.add_widget(row)
        if self._files:
            desc = ", ".join(f"{n} {cc.KIND_LABEL[k].lower().replace('svg', 'SVG')}"
                             for k, n in counts.items() if n)
            self._count_lbl.text = (f"{len(self._files)} file(s): {desc}. "
                                    "Pick a format for each group.")
        else:
            self._count_lbl.text = ("No files yet. Add files or a folder - "
                                    "images, documents, audio, video.")
        self._show_out_dir()
        self._update_controls()

    def _choose_format(self, button, kind, usable):
        groups = [(name, [v for v in values if v in usable]) for name, values in cc.GROUPS[kind]]

        def picked(value):
            button.text = value.upper() if value != "-" else "Choose format"
            self._set_target(kind, value)

        self._picker = format_picker.Picker(
            f"Convert {cc.KIND_LABEL[kind].lower().replace('svg', 'SVG')} to", groups, self._targets.get(kind, "-"),
            picked, none_label="Don't convert these")
        self._picker.open()

    def _show_out_dir(self):
        self._out_lbl.text = ("Saves to: " + friendly(self._out_dir) if self._out_dir else
                              "Saves to Pictures, Music, Movies or Documents > Srboli converted")

    def _set_target(self, kind, value):
        self._targets[kind] = value
        self._update_controls()

    def _plan(self):
        """[(source, target)] for every file whose group has a target."""
        return [(p, self._targets[cc.kind_of(p)]) for p in self._files
                if self._targets.get(cc.kind_of(p), "-") != "-"]

    def _update_controls(self):
        chosen = [self._targets.get(k, "-") for k in ("image", "svg")]
        img_on = any(t != "-" for t in chosen)
        self._opts.height = dp(40) if img_on else 0
        self._opts.opacity = 1 if img_on else 0
        self._opts.disabled = not img_on
        q_ok = any(t in ("jpg", "webp") for t in chosen)
        self._q_lbl.opacity = 1 if q_ok else 0.35
        # a drawing can be made bigger too, so the number is its size, not a ceiling
        only_svg = chosen[0] == "-" and chosen[1] != "-"
        self._maxside.hint_text = "size px" if only_svg else "max px"
        self._quality.disabled = not q_ok
        plan = self._plan()
        self._go.disabled = self._running or not plan
        self._go.text = (f"Convert {len(plan)} file{'s' if len(plan) != 1 else ''}"
                         if plan else "Convert")

    # ── pickers ───────────────────────────────────────────────────────────
    def _pick_files(self):
        if self._running:
            return
        chooser = FileChooserIconView(
            path=shared_storage_root(), multiselect=True,
            filters=[lambda folder, name: os.path.isdir(
                os.path.join(folder, name)) or bool(cc.kind_of(name))])
        layout = BoxLayout(orientation="vertical", spacing=dp(4))
        layout.add_widget(chooser)
        sel_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        all_b = Button(text="Select all here", font_size=sp(12))
        none_b = Button(text="Select none", font_size=sp(12))
        sel_row.add_widget(all_b)
        sel_row.add_widget(none_b)
        layout.add_widget(sel_row)
        btn = Button(text="Add selected files", size_hint_y=None,
                     height=dp(46))
        layout.add_widget(btn)
        popup = Popup(title="Tap files to select - tap again to unselect",
                      content=layout, size_hint=(0.94, 0.94))

        def count(*a):
            n = len([p for p in chooser.selection if os.path.isfile(p)])
            btn.text = (f"Add {n} selected file{'s' if n != 1 else ''}"
                        if n else "Add selected files")
        chooser.bind(selection=count)

        def select_all(*a):
            try:
                names = sorted(os.listdir(chooser.path))
            except OSError:
                return
            chooser.selection = [
                os.path.join(chooser.path, n) for n in names
                if os.path.isfile(os.path.join(chooser.path, n))
                and cc.kind_of(n)]
        all_b.bind(on_release=select_all)
        none_b.bind(on_release=lambda *a: setattr(chooser, "selection", []))

        def done(*a):
            popup.dismiss()
            self._add_paths([p for p in chooser.selection
                             if os.path.isfile(p)])
        btn.bind(on_release=done)
        popup.open()

    def _pick_folder(self):
        if self._running:
            return
        chooser = FileChooserIconView(path=shared_storage_root(),
                                      dirselect=True)
        layout = BoxLayout(orientation="vertical", spacing=dp(4))
        layout.add_widget(chooser)
        btn = Button(text="Add every supported file in this folder", font_size=sp(12),
                     size_hint=(None, None), size=(dp(300), dp(40)), pos_hint={"center_x": 0.5})
        layout.add_widget(btn)
        popup = Popup(title="Add folder", content=layout,
                      size_hint=(0.94, 0.94))

        def done(*a):
            folder = chooser.selection[0] if chooser.selection else \
                chooser.path
            popup.dismiss()
            try:
                names = sorted(os.listdir(folder))
            except OSError as e:
                self._status.text = f"Can't read that folder: {e}"
                return
            self._add_paths([os.path.join(folder, n) for n in names])
        btn.bind(on_release=done)
        popup.open()

    def _pick_out_dir(self):
        if self._running:
            return
        start = self._out_dir if os.path.isdir(self._out_dir) else \
            shared_storage_root()
        chooser = FileChooserIconView(path=start, dirselect=True)
        layout = BoxLayout(orientation="vertical", spacing=dp(4))
        layout.add_widget(chooser)
        btn = Button(text="Save converted files here", size_hint_y=None,
                     height=dp(46))
        layout.add_widget(btn)
        popup = Popup(title="Output folder", content=layout,
                      size_hint=(0.94, 0.94))

        def done(*a):
            self._out_dir = chooser.selection[0] if chooser.selection else \
                chooser.path
            self._save_out_dir()
            popup.dismiss()
            self._show_out_dir()
        btn.bind(on_release=done)
        popup.open()

    # ── conversion ────────────────────────────────────────────────────────
    def _start(self):
        plan = self._plan()
        if self._running or not plan:
            return
        opts = {"quality": int(self._quality.value)}
        try:
            opts["max_side"] = int(self._maxside.text) if \
                self._maxside.text.strip() else 0
        except ValueError:
            opts["max_side"] = 0
        out_dir = self._out_dir
        self._made = []
        self._send.set_files([])
        self._running = True
        self._cancel.clear()
        self._go.disabled = True
        self._stop.disabled = False
        self._bar.value = 0
        self._results.text = ""
        self._status.text = "Starting..."
        threading.Thread(target=self._worker, args=(plan, out_dir, opts),
                         daemon=True).start()

    def _worker(self, plan, out_dir, opts):
        ok, bad, skipped, lines = 0, 0, 0, []
        total = len(plan)
        for i, (src, target) in enumerate(plan):
            if self._cancel.is_set():
                lines.append("Cancelled.")
                break
            name = os.path.basename(src)
            Clock.schedule_once(
                lambda dt, i=i, n=name: self._progress(i, total, n))
            if target not in cc.targets_for(src):
                skipped += 1
                same = cc._norm(cc.ext_of(src)) == target
                lines.append(f"SKIP  {name}: " + (
                    f"already .{target}" if same else
                    f"can't turn .{cc.ext_of(src)} into .{target}"))
                continue
            try:
                dst = cc.convert_file(src, out_dir or phone_dir(target), target, opts,
                                      cancel=self._cancel)
                if _on_phone():
                    from core import android_media
                    android_media.scan_file(dst)
                ok += 1
                self._made.append(dst)
                lines.append(f"OK    {name}  ->  {os.path.basename(dst)}")
            except cc.ConvertError as e:
                bad += 1
                lines.append(f"FAIL  {name}: {e}")
                if "Cancel" in str(e):
                    break
            except Exception as e:                # never kill the worker
                bad += 1
                lines.append(f"FAIL  {name}: {type(e).__name__}: {e}")
        Clock.schedule_once(
            lambda dt: self._finished(ok, bad, skipped, lines, out_dir))

    def _progress(self, i, total, name):
        self._bar.value = 100.0 * i / max(total, 1)
        self._status.text = f"Converting {i + 1}/{total}: {name}"

    def _finished(self, ok, bad, skipped, lines, out_dir):
        self._running = False
        self._stop.disabled = True
        self._bar.value = 100 if ok and not bad else self._bar.value
        self._status.text = (f"Done: {ok} converted"
                             + (f", {bad} failed" if bad else "")
                             + (f", {skipped} skipped" if skipped else "")
                             + ((f".  Saved in {friendly(out_dir)}" if out_dir else
                                 ".  Saved in Srboli converted") if ok else ""))
        self._results.text = "\n".join(lines)
        self._send.set_files(self._made)
        self._update_controls()

    def on_leave(self, *a):
        # leaving mid-conversion lets it finish in the background; nothing to
        # unbind (no Window/Clock handlers are left registered).
        b64 = self._panels.get("base64")
        if b64 is not None:
            b64.cleanup()
