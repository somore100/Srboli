# screens/fast_transfer_screen.py
#
# Fast (parallel/batched) file transfer.
#
# The problem this solves: copying/moving a folder one file at a time
# means file 2 waits for file 1 to fully finish, even on a source/dest
# pair that could easily sustain several transfers running at once.
# This screen collects the file list up front, then keeps up to N of
# them "in flight" at the same time (a rolling window, not rigid
# discrete batches - as soon as one finishes, the next one starts,
# rather than waiting for a whole group of N to complete first).
#
# Files already there are compared by contents and handled by the rules under
# "Rules and settings", and everything copied or moved is read back and checked.
#
# The engine (file collection, planning, the parallel copy/move, the check, auto-tune and the scope note about when this helps and when it hurts)
# lives in core/transfer_core.py, Kivy-free and tested. This screen is only
# the buttons.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os, threading, time

from core.android_storage import shared_storage_root

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.checkbox import CheckBox
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.metrics import dp, sp

import app_data
from core import theme
from core.advanced import Advanced
from core.jsonio import read_json, write_json_atomic
from screens.scaffold import ToolScreen

from core.file_sorter_core import _fmt_size
from core.transfer_core import (
    collect_files_with_relpaths, detect_rotational, recommend_concurrency,
    run_transfer, autotune, clamp_workers, plan, space_needed, nesting_problem,
    empty_folders, tidy_source, Rules,
)

MODES = ["Copy", "Move"]
# what each choice says on screen -> what the engine calls it
SAME = {"Skip it": "skip", "Replace it": "replace", "Keep both": "both"}
DIFFERENT = {"Keep both": "both", "Replace": "replace", "Newer one wins": "newer", "Skip": "skip"}
ORIGINALS = {"Leave the original": False, "Delete the original": True}
SHOWN = 200                     # lines of the report on screen


def _settings_path():
    return os.path.join(app_data.subdir("config"), "fast_copy.json")


def _word(choices, value, default):
    return next((word for word, v in choices.items() if v == value), default)


class FastTransferScreen(ToolScreen):
    title = "Fast Copy"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._source = ""
        self._dest = ""
        self._pairs = None          # last Analyze result
        self._busy = False
        self._stop_requested = False
        self._transferred_bytes = 0
        self._done_count = 0
        self._go = False            # start copying once the folder has been looked at
        self._asked_move = False
        self._skip_check = False
        self._checking = False
        self._recommended = 4
        self._problems, self._empty = [], []
        saved = read_json(_settings_path(), {})

        root = self.body
        root.add_widget(self._line("Copies a folder, several files at once. Best for lots of "
                                   "small files.", 40))

        self._folder_btns = []

        def folder(number, text, which):
            b = Button(text=f"{number}. {text}", size_hint_y=None, height=dp(48))
            b.bind(on_release=lambda *a: self._pick_folder(which))
            self._folder_btns.append(b)
            root.add_widget(b)
            lbl = self._line("(none chosen)", 22, color=(0.7, 0.9, 0.7, 1))
            lbl.shorten, lbl.shorten_from = True, "left"
            root.add_widget(lbl)
            return lbl

        self._src_lbl = folder(1, "Choose what to copy", "source")
        self._dst_lbl = folder(2, "Choose where to", "dest")

        act_row = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(6))
        self._start_btn = Button(text="Copy", font_size=sp(17), background_color=theme.ACCENT)
        self._start_btn.bind(on_release=lambda *a: self.start())
        self._stop_btn = Button(text="Stop", disabled=True, size_hint_x=None, width=dp(80))
        self._stop_btn.bind(on_release=self._request_stop)
        act_row.add_widget(self._start_btn)
        act_row.add_widget(self._stop_btn)
        root.add_widget(act_row)

        self._status = self._line("", 40, color=(0.6, 0.8, 1, 1))
        root.add_widget(self._status)
        self._summary = self._line("", 22, color=(0.65, 0.68, 0.75, 1))
        self._summary.shorten, self._summary.shorten_from = True, "right"
        root.add_widget(self._summary)

        adv = self.advanced = Advanced("Rules and settings")
        opt_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self._mode_spinner = Spinner(text="Copy", values=MODES, size_hint_x=None, width=dp(100))
        self._mode_spinner.bind(text=lambda *a: self._mark_stale())
        opt_row.add_widget(Label(text="Do:", font_size=sp(12), size_hint_x=None, width=dp(30)))
        opt_row.add_widget(self._mode_spinner)
        self._recursive_cb = CheckBox(active=saved.get("recursive", True), size_hint=(None, None),
                                      size=(dp(24), dp(40)))
        self._recursive_cb.bind(active=lambda *a: (self._mark_stale(), self._remember()))
        opt_row.add_widget(self._recursive_cb)
        opt_row.add_widget(self._line("Include subfolders", 40))
        adv.add(opt_row)

        def rule(text, choices, value):
            row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
            row.add_widget(self._line(text, 40))
            pick = Spinner(text=_word(choices, value, next(iter(choices))), values=list(choices),
                           font_size=sp(12), size_hint_x=None, width=dp(150))
            pick.bind(text=lambda *a: self._remember())
            row.add_widget(pick)
            adv.add(row)
            return pick

        self._same_pick = rule("Identical file already there", SAME, saved.get("same"))
        self._diff_pick = rule("Same name, different contents", DIFFERENT, saved.get("different"))
        self._orig_pick = rule("Moving an identical file", ORIGINALS, saved.get("drop_same"))

        other_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(8))
        self._other_cb = CheckBox(active=bool(saved.get("other_names")), size_hint=(None, None),
                                  size=(dp(24), dp(36)))
        self._other_cb.bind(active=lambda *a: self._remember())
        other_row.add_widget(self._other_cb)
        other_row.add_widget(self._line("Skip files that are there under another name", 36))
        adv.add(other_row)

        conc_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(8))
        conc_row.add_widget(self._line("Split into (files at once)", 36))
        self._concurrency_input = TextInput(text=str(saved.get("workers") or ""), multiline=False,
                                            input_filter="int", hint_text="auto",
                                            font_size=sp(13), size_hint_x=None, width=dp(70))
        self._concurrency_input.bind(text=lambda *a: self._remember())
        conc_row.add_widget(self._concurrency_input)
        adv.add(conc_row)
        self._recommend_lbl = self._line("Empty means automatic. Auto-tune measures what is best.",
                                         40, color=(0.8, 0.8, 0.5, 1))
        adv.add(self._recommend_lbl)

        tune_row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        self._analyze_btn = Button(text="Analyze")
        self._analyze_btn.bind(on_release=self._run_analyze)
        self._tune_btn = Button(text="Auto-tune", disabled=True)
        self._tune_btn.bind(on_release=self._run_tune)
        tune_row.add_widget(self._analyze_btn)
        tune_row.add_widget(self._tune_btn)
        adv.add(tune_row)

        # settings and the report scroll together, so a small screen loses nothing
        log_sv = ScrollView(do_scroll_x=False)
        below = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
        below.bind(minimum_height=below.setter("height"))
        below.add_widget(adv)
        self._log_lbl = Label(text="", font_size=sp(11), halign="left",
                              valign="top", size_hint_y=None, markup=False)
        self._log_lbl.bind(texture_size=lambda *a: setattr(
            self._log_lbl, "height", self._log_lbl.texture_size[1]))
        self._log_lbl.bind(width=lambda *a: setattr(
            self._log_lbl, "text_size", (self._log_lbl.width, None)))
        below.add_widget(self._log_lbl)
        log_sv.add_widget(below)
        root.add_widget(log_sv)
        self._say_rules()

    # ── rules ───────────────────────────────────────────────────────────
    def rules(self):
        return Rules(SAME[self._same_pick.text], DIFFERENT[self._diff_pick.text],
                     self._other_cb.active, ORIGINALS[self._orig_pick.text])

    def _say_rules(self):
        r = self.rules()
        self._summary.text = (f"Identical: {self._same_pick.text.lower()}.  Same name: "
                              f"{self._diff_pick.text.lower()}.  At once: "
                              f"{self._concurrency_input.text or 'auto'}."
                              + ("  Originals of identical files are deleted."
                                 if r.drop_same else ""))

    def _remember(self):
        if not hasattr(self, "_log_lbl"):
            return                      # still being built
        self._say_rules()
        data = self.rules()._asdict()
        data.update(workers=self._concurrency_input.text,
                    recursive=self._recursive_cb.active)
        try:
            write_json_atomic(_settings_path(), data)
        except OSError:
            pass

    def _workers(self):
        return clamp_workers(self._concurrency_input.text or self._recommended)

    @staticmethod
    def _line(text, height, **kw):
        lbl = Label(text=text, font_size=sp(12), halign="left", valign="middle",
                    size_hint_y=None, height=dp(height), **kw)
        lbl.bind(size=lambda w, v: setattr(w, "text_size", v))
        return lbl

    def send_out(self):
        return {"folder": self._dest or self._source}

    def start(self):
        """The one big button: look at the folder, then copy (a move asks once more)."""
        if self._busy:
            return
        if self._mode_spinner.text == "Move" and self._asked_move and self._pairs:
            self._run_transfer()
        else:                           # always look again: the folder may have changed
            self._go = True
            self._run_analyze()

    # ── folder picking ──────────────────────────────────────────────────
    def _pick_folder(self, which):
        if self._busy:
            return
        chooser = FileChooserIconView(path=shared_storage_root(),
                                      dirselect=True)
        popup = Popup(title="Choose a folder", content=BoxLayout(),
                      size_hint=(0.9, 0.9))

        def _use(*a):
            if chooser.selection:
                folder = chooser.selection[0]
                if os.path.isfile(folder):
                    folder = os.path.dirname(folder)
                if which == "source":
                    self._source = folder
                    self._src_lbl.text = folder
                else:
                    self._dest = folder
                    self._dst_lbl.text = folder
                self._mark_stale()
            popup.dismiss()

        btn_row = BoxLayout(size_hint_y=None, height=dp(40))
        use_btn = Button(text="Use this folder")
        use_btn.bind(on_release=_use)
        cancel_btn = Button(text="Cancel")
        cancel_btn.bind(on_release=lambda *a: popup.dismiss())
        btn_row.add_widget(use_btn)
        btn_row.add_widget(cancel_btn)
        wrapper = BoxLayout(orientation="vertical")
        wrapper.add_widget(chooser)
        wrapper.add_widget(btn_row)
        popup.content = wrapper
        popup.open()

    def _mark_stale(self):
        self._pairs = None
        self._asked_move = False
        self._start_btn.text = self._mode_spinner.text
        self._tune_btn.disabled = True

    # ── analyze ──────────────────────────────────────────────────────────
    def _run_analyze(self, *a):
        if self._busy:
            return
        if not self._source or not self._dest:
            self._go = False
            self._status.text = "Choose what to copy and where to, first."
            return
        problem = nesting_problem(self._source, self._dest, self._recursive_cb.active)
        if not problem and not os.path.isdir(self._source):
            problem = "The folder to copy is no longer there."
        if problem:
            self._go = False
            self._status.text = problem
            return

        self._set_busy(True)
        self._status.text = "Analyzing..."
        self._log_lbl.text = ""
        recursive = self._recursive_cb.active
        source, dest = self._source, self._dest

        def worker():
            problems = []
            pairs = collect_files_with_relpaths(source, recursive, problems)
            self._problems = problems
            self._empty = empty_folders(source) if recursive else []
            total_size = 0
            for p, _ in pairs:
                try:
                    total_size += os.path.getsize(p)
                except OSError:
                    pass
            avg_size = (total_size / len(pairs)) if pairs else 0
            rotational = detect_rotational(dest)
            concurrency, reason = recommend_concurrency(
                len(pairs), avg_size, rotational)
            Clock.schedule_once(lambda dt: self._on_analyze_done(
                pairs, total_size, avg_size, rotational, concurrency, reason))

        threading.Thread(target=worker, daemon=True).start()

    def _on_analyze_done(self, pairs, total_size, avg_size, rotational,
                          concurrency, reason):
        self._set_busy(False)
        self._pairs = pairs
        self._recommended = concurrency
        self._tune_btn.disabled = not pairs

        disk_note = {True: "spinning hard drive (or reports as one)",
                     False: "SSD/NVMe-like (non-rotational)",
                     None: "couldn't determine"}[rotational]
        self._recommend_lbl.text = f"Recommended: {concurrency} - {reason}"
        self._status.text = (
            f"{len(pairs)} files, {_fmt_size(total_size)} total, "
            f"avg {_fmt_size(avg_size)}/file. Destination: {disk_note}.")
        nothing = not pairs and not self._empty
        self._log_lbl.text = "\n".join((["No files found in the source folder."] if nothing else [])
                                       + self._problems[:SHOWN])
        go, self._go = self._go, False
        if not go or nothing:
            return
        if self._mode_spinner.text == "Move":
            self._asked_move = True
            self._status.text = (f"{len(pairs)} files will be moved and removed from where "
                                 "they are. Press Move again to start.")
        else:
            self._run_transfer()

    def _set_busy(self, busy):
        self._busy = busy
        for b in [self._analyze_btn, self._start_btn, self._tune_btn] + self._folder_btns:
            b.disabled = busy
        self._stop_btn.disabled = True

    # ── auto-tune ────────────────────────────────────────────────────────
    def _run_tune(self, *a):
        if self._busy or not self._pairs:
            return
        self._set_busy(True)
        self._stop_requested = False
        self._stop_btn.disabled = False
        self._log_lbl.text = ""
        pairs, dest = self._pairs, self._dest

        def status(text):
            Clock.schedule_once(lambda dt: setattr(self._status, "text", text))

        def worker():
            try:
                out = autotune(
                    pairs, dest, stop_check=lambda: self._stop_requested,
                    progress=lambda w, i, n: status(
                        f"Auto-tune: trying {w} worker(s) ({i + 1}/{n})..."))
                err = None
            except Exception as e:
                out, err = None, str(e)
            Clock.schedule_once(lambda dt: self._on_tune_done(out, err))

        threading.Thread(target=worker, daemon=True).start()

    def _on_tune_done(self, out, err):
        self._set_busy(False)
        if err:
            self._status.text = f"Auto-tune failed: {err}"
            return
        if out is None:
            self._status.text = ("Auto-tune stopped." if self._stop_requested
                                 else "Auto-tune needs at least 8 smaller files "
                                      "to measure - use the recommendation above.")
            return
        self._concurrency_input.text = str(out["best"])
        rows = "   ".join(f"{w}: {mbs:.0f} MB/s" for w, _sec, mbs in out["results"])
        self._recommend_lbl.text = f"Measured best: {out['best']}"
        self._status.text = (f"Auto-tune on {out['sample_files']} of your files "
                             f"({_fmt_size(out['sample_bytes'])}) - using "
                             f"{out['best']} workers.")
        self._log_lbl.text = f"Workers: MB/s\n{rows}"

    # ── transfer ─────────────────────────────────────────────────────────
    def _run_transfer(self, *a):
        if self._busy or self._pairs is None:
            return
        concurrency, warning = self._workers()
        self._set_busy(True)
        self._stop_requested = self._skip_check = self._checking = False
        self._stop_btn.text = "Stop"
        self._stop_btn.disabled = False
        self._transferred_bytes = 0
        self._done_count = 0
        self._log_lbl.text = warning or ""

        pairs, source, dest = self._pairs, self._source, self._dest
        mode = "move" if self._mode_spinner.text == "Move" else "copy"
        rules, recursive, empty = self.rules(), self._recursive_cb.active, self._empty
        total = len(pairs)
        t_start = time.time()

        def say(text):
            Clock.schedule_once(lambda dt: setattr(self._status, "text", text))

        def on_result(status, abs_path, dest_path, extra):
            self._done_count += 1
            if status == "done":
                self._transferred_bytes += (extra or 0)
            speed = self._transferred_bytes / max(time.time() - t_start, 1e-6) / (1024 * 1024)
            say(f"{'Moving' if mode == 'move' else 'Copying'}... {self._done_count}/{total} "
                f"files, {speed:.1f} MB/s, {concurrency} at once")

        def progress(stage, done, count):
            if stage == "compare":
                say(f"Looking at what is already there... {done}/{count}")
            else:
                if not self._checking:
                    self._checking = True
                    Clock.schedule_once(lambda dt: setattr(self._stop_btn, "text", "Skip check"))
                    Clock.schedule_once(lambda dt: setattr(self._stop_btn, "disabled", False))
                say(f"Checking every file against its original... {done}/{count}")

        def worker():
            results, error = None, None
            try:
                stop = lambda: self._stop_requested
                items = plan(pairs, dest, rules, concurrency, stop,
                             lambda i, n: progress("compare", i, n))
                need, free = space_needed(items, mode, dest)
                if free is not None and need > free:
                    error = (f"Not enough room there: {_fmt_size(need)} needed, "
                             f"{_fmt_size(free)} free. Nothing was copied.")
                else:
                    results = run_transfer(
                        pairs, dest, mode, concurrency, rules=rules, items=items,
                        stop_check=stop, on_result=on_result, progress=progress,
                        skip_check=lambda: self._skip_check)
                    if recursive and not self._stop_requested:
                        for folder in empty:
                            try:
                                os.makedirs(os.path.join(dest, folder), exist_ok=True)
                            except OSError as e:
                                self._problems.append(f"{folder}: {e}")
                        if mode == "move":
                            tidy_source(source)
            except Exception as e:                  # never leave the screen stuck
                error = f"It stopped on a problem: {e}"
            Clock.schedule_once(lambda dt: self._on_transfer_done(results, mode, error))

        threading.Thread(target=worker, daemon=True).start()

    def _request_stop(self, *a):
        if self._checking:
            self._skip_check = True
            self._status.text = "Leaving out the rest of the check..."
        else:
            self._stop_requested = True
            self._status.text = "Stopping... (finishing files already in flight)"
        self._stop_btn.disabled = True

    def _on_transfer_done(self, results, mode, error):
        self._set_busy(False)
        self._stop_btn.text = "Stop"
        self._pairs = None
        self._asked_move = False
        self._checking = False
        if results is None:
            self._status.text = error or "Nothing was done."
            return
        count = {}
        for status, *_rest in results:
            count[status] = count.get(status, 0) + 1
        moved = "moved" if mode == "move" else "copied"
        parts = [f"{count.get('done', 0)} {moved} and checked"]
        for status, words in (("same", "already there"), ("kept", "left by your rules"),
                              ("unchecked", f"{moved} but not checked"), ("skipped", "in use"),
                              ("stopped", "not started"), ("error", "with a problem"),
                              ("bad", "failed the check")):
            if count.get(status):
                parts.append(f"{count[status]} {words}")
        head = "Stopped" if self._stop_requested else "Done"
        self._status.text = f"{head}. " + ", ".join(parts) + "."

        order = {"bad": 0, "error": 1, "skipped": 2, "unchecked": 3, "kept": 4, "same": 5}
        lines = [f"{status.upper()} {src}: {extra}" for status, src, _dst, extra in
                 sorted((r for r in results if r[0] in order), key=lambda r: order[r[0]])]
        lines = self._problems + lines
        if not lines:
            lines = ["Every file was read back and matches its original."]
        more = len(lines) - SHOWN
        self._log_lbl.text = "\n".join(lines[:SHOWN]) + (f"\n... and {more} more" if more > 0 else "")
