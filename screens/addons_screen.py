# screens/addons_screen.py - other people's command-line programs as screens (core/addons_core).
# Three views in one screen: the list, one add-on (fields, Run, output), and Arrange mode.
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
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import addons_core as A
from core import theme
from core.tickbox import TickBox
from core.export_core import export_dir
from screens.backup_screen import pick_folder
from screens.dialogs import confirm_popup
from screens.scaffold import ToolScreen

WARNING = ("This runs someone else's program on your computer, and it can reach your files. "
           "Only add what you trust.")
BOXED_WARNING = ("This is someone else's program. It is installed and run in a sandbox: it sees "
                 "the folder and files you give it, and has no internet unless you allow it. A "
                 "sandbox lowers the risk, it does not remove it: only add what you trust.")
OUTPUT_LINES = 500


def _btn(text, fn, h=40, **kw):
    kw.setdefault("font_size", sp(13))
    if h:
        kw.update(size_hint_y=None, height=dp(h))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: fn())
    return b


def _text(text, size=12, color=None, **kw):
    """A label that wraps and grows with its text."""
    lbl = Label(text=text, font_size=sp(size), size_hint_y=None, halign="left", valign="top",
                color=color or (1, 1, 1, 1), **kw)
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1] + dp(4)))
    return lbl


def _column():
    sv = ScrollView(do_scroll_x=False)
    col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
    col.bind(minimum_height=col.setter("height"))
    sv.add_widget(col)
    return sv, col


def pick_file(title, on_pick):
    from core.android_storage import shared_storage_root
    chooser = FileChooserIconView(path=shared_storage_root())
    lay = BoxLayout(orientation="vertical")
    lay.add_widget(chooser)
    pop = Popup(title=title, content=lay, size_hint=(0.92, 0.92))

    def use():
        if chooser.selection:
            pop.dismiss()
            on_pick(chooser.selection[0])
    lay.add_widget(_btn("Use this file", use, 44))
    pop.open()


class AddonsScreen(ToolScreen):
    title = "Add-ons"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.addon = None
        self.command = ""
        self.arranging = False
        self.running = None
        self.worker = None
        self._values = {}           # (addon, command) -> {field: value}, kept while moving around
        self._lines = []
        self._cancel = threading.Event()
        self.status = ""
        self.show_list()

    def on_enter(self, *a):
        if self.addon is None and not self._busy():
            self.show_list()

    def _busy(self):
        return bool(self.worker and self.worker.is_alive())

    # -- the list --------------------------------------------------------------
    def show_list(self):
        self.addon, self.arranging = None, False
        self.body.clear_widgets()
        if not A.supported():
            self.body.add_widget(_text("Add-ons are programs for a computer; phones can't run them.", 14))
            return
        self.body.add_widget(_text(
            "Turn a command-line program into a screen: give a GitHub link, a folder with its "
            "source, or the name of a program you already have.", 12, theme.MUTED))
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.source = TextInput(multiline=False, hint_text="github.com/owner/project  or  ffmpeg",
                                font_size=sp(13))
        self.source.bind(on_text_validate=lambda *a: self.add())
        row.add_widget(self.source)
        row.add_widget(_btn("Add", self.add, 0, size_hint_x=None, width=dp(80)))
        self.body.add_widget(row)
        self.note = _text(self.status, 12, (0.95, 0.85, 0.55, 1))
        self.body.add_widget(self.note)
        self.cancel_btn = _btn("Cancel", self._cancel.set, 36)
        sv, col = _column()
        for addon in A.all_addons():
            v = A.current(addon)
            col.add_widget(_btn(f"{addon['name']}   ({v['id']})",
                                lambda a=addon["id"]: self.open(a), 46))
        if not col.children:
            col.add_widget(_text("Nothing added yet.", 12, theme.MUTED))
        self.body.add_widget(sv)
        self.log = TextInput(readonly=True, font_size=sp(11), size_hint_y=None, height=0,
                             opacity=0, text="")
        self.body.add_widget(self.log)

    def _say(self, text):
        self.status = text
        if getattr(self, "note", None):
            self.note.text = text

    def _work(self, fn, done):
        def run():
            try:
                result, error = fn(), ""
            except Exception as e:
                result, error = None, str(e) or type(e).__name__
            Clock.schedule_once(lambda dt: done(result, error))
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def add(self):
        source = self.source.text.strip()
        if self._busy() or not source:
            return
        self._say("Looking...")

        def done(made, error):
            if error:
                return self._say(error)
            self._say("")
            self.confirm(made)
        self._work(lambda: A.plan(source), done)

    def confirm(self, made, addon=None):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        sv, col = _column()
        col.add_widget(_text(made["say"], 13))
        col.add_widget(_text(WARNING if A.box.available() else BOXED_WARNING, 12, (0.95, 0.7, 0.55, 1)))
        box.add_widget(sv)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        box.add_widget(row)
        pop = Popup(title=f"Add {made['name']}?", content=box, size_hint=(0.8, 0.6))
        row.add_widget(_btn("Yes, install it", lambda: (pop.dismiss(), self.install(made, addon)), 0))
        row.add_widget(_btn("No", pop.dismiss, 0))
        pop.open()
        return pop

    def install(self, made, addon=None):
        self._cancel.clear()
        if addon is not None:
            self.show_list()
        self._lines = []
        self.log.height, self.log.opacity = dp(150), 1
        if self.cancel_btn.parent is None:
            self.body.add_widget(self.cancel_btn)
        self._say(f"Installing {made['name']}...")

        def log(line):
            self._lines = (self._lines + [line])[-200:]
            Clock.schedule_once(lambda dt: setattr(self.log, "text", "\n".join(self._lines)))

        def done(result, error):
            self.body.remove_widget(self.cancel_btn)
            if error:
                return self._say(error)
            self.status = ""
            self.open(result["id"])
        self._work(lambda: A.install(made, addon, log, self._cancel.is_set), done)

    # -- one add-on ------------------------------------------------------------
    def open(self, addon_id):
        addon = A.load(addon_id)
        if not addon:
            return self.show_list()
        self.addon, self.arranging = addon, False
        names = [c["name"] for c in A.current(addon)["screen"]["commands"]]
        self.command = self.command if self.command in names else (names[0] if names else "")
        self._lines = []
        self.draw()

    def draw(self):
        addon, spec = self.addon, A.current(self.addon)["screen"]
        self.body.clear_widgets()
        top = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        top.add_widget(_btn("< Add-ons", self.show_list, 0, size_hint_x=None, width=dp(96)))
        name = Label(text=f"[b]{addon['name']}[/b]  {addon['current']}", markup=True,
                     font_size=sp(13), shorten=True, halign="left", valign="middle")
        name.bind(size=lambda w, v: setattr(w, "text_size", v))
        top.add_widget(name)
        for text, fn, width in (("Versions", self.versions, 88),
                                ("Done" if self.arranging else "Arrange", self.toggle_arrange, 80),
                                ("Remove", self.ask_remove, 80)):
            top.add_widget(_btn(text, fn, 0, size_hint_x=None, width=dp(width)))
        self.body.add_widget(top)
        if spec["commands"]:
            self.command_sp = Spinner(text=self.command, values=[c["name"] for c in spec["commands"]],
                                      size_hint_y=None, height=dp(40))
            self.command_sp.bind(text=self._on_command)
            self.body.add_widget(self.command_sp)
            about = next((c["help"] for c in spec["commands"] if c["name"] == self.command), "")
        else:
            about = spec.get("about", "")
        if about:
            self.body.add_widget(_text(about, 11, theme.MUTED))
        sv, col = _column()
        self.inputs = {}
        saved = self._values.setdefault((addon["id"], self.command), {})
        shown = A.fields(addon, self.command, everything=self.arranging)
        for f in shown:
            col.add_widget(self._arrange_row(f) if self.arranging else self._field_row(f, saved))
        if not shown:
            col.add_widget(_text("Its help lists no options here. Type any in the box below.",
                                 12, theme.MUTED))
        self.body.add_widget(sv)
        if not self.arranging:
            self.body.add_widget(self._safety_row())
        if self.arranging:
            self.body.add_widget(_btn("Put everything back as it was", self.reset_arrange, 36))
            return
        self.extra = self._line("Extra arguments", saved.get("\0extra", ""))
        self.folder = self._line("Run in folder", self._values.get(addon["id"], ""), folder=True)
        if A.sandboxed(addon):
            self.folder.hint_text = "empty: Download/Srboli add-ons"
        self.extra.bind(text=lambda w, v: (saved.__setitem__("\0extra", v), self.preview()))
        self.folder.bind(text=lambda w, v: self._values.__setitem__(addon["id"], v))
        self.shown = _text("", 11, (0.7, 0.85, 1, 1))
        self.body.add_widget(self.shown)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.run_btn = _btn("Run", self.run, 0, background_color=(0.2, 0.55, 0.25, 1))
        self.stop_btn = _btn("Stop", self.stop, 0, disabled=self.running is None)
        row.add_widget(self.run_btn)
        row.add_widget(self.stop_btn)
        row.add_widget(_btn("Its help", self.show_help, 0))
        self.body.add_widget(row)
        self.output = TextInput(readonly=True, font_size=sp(11), text="\n".join(self._lines))
        self.body.add_widget(self.output)
        self.answer = TextInput(multiline=False, hint_text="If it asks something, type here + Enter",
                                size_hint_y=None, height=dp(34), font_size=sp(12),
                                text_validate_unfocus=False)
        self.answer.bind(on_text_validate=self._send)
        self.body.add_widget(self.answer)
        self.preview()

    def _safety_row(self):
        why = A.box.available()
        if why:
            return _text("No sandbox: it can reach your files. " + why, 11, (0.95, 0.7, 0.55, 1))
        on = A.sandboxed(self.addon)
        net = not on or self.addon.get("network", False)
        row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        row.add_widget(_btn(f"Sandbox: {'on' if on else 'off'}", self.toggle_sandbox, 0))
        row.add_widget(_btn(f"Internet: {'allowed' if net else 'blocked'}", self.toggle_network, 0,
                            disabled=not on))
        return row

    def toggle_sandbox(self):
        def put(on):
            self.addon["sandbox"] = on
            A.save(self.addon)
            self.draw()
        if not A.sandboxed(self.addon):
            return put(True)
        confirm_popup("Turn the sandbox off?", f"{self.addon['name']} will reach all your files "
                      "and the internet.", lambda: put(False), "Turn off")

    def toggle_network(self):
        self.addon["network"] = not self.addon.get("network", False)
        A.save(self.addon)
        self.draw()

    def _work_folder(self):
        """Where it runs when no folder is chosen."""
        if not A.sandboxed(self.addon):
            return os.path.expanduser("~")
        path = os.path.join(export_dir(), "Srboli add-ons", A._slug(self.addon["name"]))
        os.makedirs(path, exist_ok=True)
        return path

    def _line(self, label, value, folder=False):
        row = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(6))
        row.add_widget(Label(text=label, font_size=sp(12), size_hint_x=None, width=dp(120)))
        box = TextInput(text=value, multiline=False, font_size=sp(12))
        row.add_widget(box)
        if folder:
            row.add_widget(_btn("...", lambda: pick_folder(
                label, box.text, lambda p: setattr(box, "text", p)), 0, size_hint_x=None, width=dp(44)))
        self.body.add_widget(row)
        return box

    def _field_row(self, f, saved):
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        box.bind(minimum_height=box.setter("height"))
        name, label = f["name"], f["label"] + (" *" if f["required"] else "")

        def keep(value):
            saved[name] = value
            self.preview()
        if f["kind"] == "flag":
            w = TickBox(label, active=bool(saved.get(name)), size_hint_x=1, size_hint_y=None,
                        height=dp(38))
            w.bind(active=lambda i, v: keep(v))
            box.add_widget(w)
        else:
            row = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
            row.add_widget(Label(text=label, font_size=sp(12), size_hint_x=0.3, shorten=True))
            if f["kind"] == "choice":
                w = Spinner(text=saved.get(name) or "(not set)", values=["(not set)"] + f["choices"])
                w.bind(text=lambda i, v: keep("" if v == "(not set)" else v))
                row.add_widget(w)
            else:
                w = TextInput(text=saved.get(name, ""), multiline=False, font_size=sp(12),
                              hint_text=f.get("value", ""))
                w.bind(text=lambda i, v: keep(v))
                row.add_widget(w)
                if f["kind"] in ("file", "folder"):
                    def browse(w=w, kind=f["kind"]):
                        fill = lambda p: setattr(w, "text", p)
                        if kind == "folder":
                            pick_folder(label, w.text, fill)
                        else:
                            pick_file(label, fill)
                    row.add_widget(_btn("...", browse, 0, size_hint_x=None, width=dp(44)))
            box.add_widget(row)
        self.inputs[name] = w
        if f["help"]:
            box.add_widget(_text(f["help"], 10, theme.MUTED))
        return box

    def _arrange_row(self, f):
        row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
        name = TextInput(text=f["label"], multiline=False, font_size=sp(12))
        name.bind(on_text_validate=lambda w: self.arrange(f["name"], label=w.text),
                  focus=lambda w, focused: focused or w.text == f["label"]
                  or self.arrange(f["name"], label=w.text))
        row.add_widget(name)
        row.add_widget(_btn("Up", lambda: self.arrange(f["name"], move=-1), 0, size_hint_x=None, width=dp(52)))
        row.add_widget(_btn("Down", lambda: self.arrange(f["name"], move=1), 0, size_hint_x=None, width=dp(60)))
        row.add_widget(_btn("Show" if f["hidden"] else "Hide",
                            lambda: self.arrange(f["name"], hidden=not f["hidden"]), 0,
                            size_hint_x=None, width=dp(60)))
        return row

    def arrange(self, name, **change):
        A.arrange(self.addon, self.command, name, **change)
        Clock.schedule_once(lambda dt: self.addon and self.draw())

    def toggle_arrange(self):
        self.arranging = not self.arranging
        self.draw()

    def reset_arrange(self):
        A.reset_layout(self.addon, self.command)
        self.draw()

    def _on_command(self, spinner, text):
        self.command = text
        Clock.schedule_once(lambda dt: self.addon and self.draw())

    def values(self):
        return self._values.get((self.addon["id"], self.command), {})

    def argv(self):
        values = self.values()
        return A.build_argv(self.addon, self.command, values, values.get("\0extra", ""))

    def preview(self):
        if not getattr(self, "shown", None) or self.arranging:
            return
        try:
            argv = self.argv()
            argv[0] = os.path.basename(argv[0])
            self.shown.text = "Will run:  " + " ".join(f'"{a}"' if " " in a else a for a in argv)
        except A.AddonError as e:
            self.shown.text = str(e)

    def show_help(self):
        box = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))
        box.add_widget(TextInput(text=A.current(self.addon)["screen"].get("help", "") or "It printed none.",
                                 readonly=True, font_size=sp(11)))
        pop = Popup(title=f"{self.addon['name']} --help", content=box, size_hint=(0.92, 0.9))
        box.add_widget(_btn("Close", pop.dismiss, 42))
        pop.open()

    # -- running ---------------------------------------------------------------
    def _out(self, line):
        def add(dt):
            self._lines = (self._lines + [line])[-OUTPUT_LINES:]
            if self.addon and getattr(self, "output", None):
                self.output.text = "\n".join(self._lines)
        Clock.schedule_once(add)

    def run(self):
        if self.running:
            return
        folder = self.folder.text.strip() or self._work_folder()
        if not os.path.isdir(folder):
            return self._out(f"No such folder: {folder}")
        missing = [f["label"] for f in A.fields(self.addon, self.command)
                   if f["required"] and not self.values().get(f["name"])]
        if missing and not self.values().get("\0extra"):
            return self._out("Still empty: " + ", ".join(missing))
        addon, version = self.addon, self.addon["current"]

        def over(code):
            def finish(dt):
                self.running = None
                self._lines.append(f"-- finished, code {code} --")
                # it ran and did its job: remember this version as one to go back to
                if code == 0:
                    fresh = A.load(addon["id"])
                    if fresh and fresh["current"] == version:
                        A.mark_works(fresh)
                        if self.addon and self.addon["id"] == fresh["id"]:
                            self.addon = fresh
                if self.addon and getattr(self, "output", None):
                    self.output.text = "\n".join(self._lines)
                    self.stop_btn.disabled = True
            Clock.schedule_once(finish)
        try:
            argv = A.boxed(self.addon, self.argv(), folder)
            self._lines = [f"(in {folder})"]
            self.running = A.Running(argv, folder, self._out, over)
        except A.AddonError as e:
            return self._out(str(e))
        self.stop_btn.disabled = False

    def stop(self):
        if self.running:
            self.running.stop()

    def _send(self, box):
        if self.running and box.text:
            self.running.send(box.text)
            self._out("> " + box.text)
        box.text = ""

    # -- versions and removing ---------------------------------------------------
    def versions(self):
        addon = self.addon
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        sv, col = _column()
        col.add_widget(_text("Each version has its own folder. A version that ran fine is kept, "
                             "so an update that breaks can be undone.", 12, theme.MUTED))
        pop = Popup(title=f"{addon['name']} versions", content=box, size_hint=(0.85, 0.75))
        for v in reversed(addon["versions"]):
            marks = [m for m, on in (("in use", v["id"] == addon["current"]), ("works", v["works"])) if on]
            text = f"{v['id']}  added {v['added']}" + (f"   [{', '.join(marks)}]" if marks else "")
            col.add_widget(_btn(text, lambda i=v["id"]: (pop.dismiss(), self.use_version(i)), 42))
        box.add_widget(sv)
        if A.current(addon)["kind"] != "command":
            box.add_widget(_btn("Look for a newer version", lambda: (pop.dismiss(), self.update_addon()), 42))
        else:
            col.add_widget(_text("This one is installed on the computer itself, so Srboli keeps no "
                                 "older copies of it.", 12, theme.MUTED))
        box.add_widget(_btn("Close", pop.dismiss, 40))
        pop.open()
        return pop

    def use_version(self, version_id):
        A.use_version(self.addon, version_id)
        self.draw()

    def update_addon(self):
        if self._busy():
            return
        addon = self.addon
        self._out("Looking for a newer version...")

        def done(made, error):
            if error:
                return self._out(error)
            have = [v["id"] for v in addon["versions"]]
            if made["version"] in have:
                return self._out(f"You have the newest ({made['version']}).")
            self.confirm(made, addon)
        self._work(lambda: A.plan(addon["source"]), done)

    def ask_remove(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        box.add_widget(Label(text=f"Remove {self.addon['name']} and every version of it?", font_size=sp(13)))
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        box.add_widget(row)
        pop = Popup(title="Remove add-on", content=box, size_hint=(0.7, 0.35))

        def yes():
            pop.dismiss()
            self.stop()
            A.remove(self.addon["id"])
            self.show_list()
        row.add_widget(_btn("Remove", yes, 0))
        row.add_widget(_btn("Cancel", pop.dismiss, 0))
        pop.open()
        return pop
