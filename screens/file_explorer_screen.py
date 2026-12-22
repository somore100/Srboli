# screens/file_explorer_screen.py - Srboli's own file browser: go through folders
# (with the icons Folder Colors gave them), open files in Srboli's tools, rename,
# copy, move and delete.
import mimetypes
import os
import subprocess
import sys
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import platform

from core import explorer_core as core
from core import folder_icons_core as icons
from core import theme
from core.android_storage import shared_storage_root
from screens.dialogs import confirm_popup, message_popup
from screens.scaffold import ToolScreen


def _btn(text, cb, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: cb())
    return b


def _system_open(path):
    if platform == "android":
        from core import android_media
        android_media.view_file(path)
    elif sys.platform.startswith("win"):
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


class FileExplorerScreen(ToolScreen):
    title = "File Explorer"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.folder = shared_storage_root()
        self.clip = None                  # (path, move?)
        self.hidden = False
        self._busy = False
        self._plain = None

        nav = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        nav.add_widget(_btn("Up", self.up, size_hint_x=None, width=dp(56)))
        self.path_in = TextInput(multiline=False, font_size=sp(12))
        self.path_in.bind(on_text_validate=lambda *a: self.go(self.path_in.text))
        nav.add_widget(self.path_in)
        self.places = Spinner(text="Places", size_hint_x=None, width=dp(96), font_size=sp(12),
                              values=[n for n, _p in core.places(self.folder)])
        self.places.bind(text=self._place)
        nav.add_widget(self.places)
        self.body.add_widget(nav)

        self.search = TextInput(hint_text="Search this folder", multiline=False,
                                size_hint_y=None, height=dp(38), font_size=sp(13))
        self.search.bind(text=lambda *a: self.refresh())
        self.body.add_widget(self.search)

        sv = ScrollView(do_scroll_x=False)
        self.rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        sv.add_widget(self.rows)
        self.sv = sv
        self.body.add_widget(sv)

        self.status = Label(text="", font_size=sp(11), color=theme.MUTED, size_hint_y=None,
                            height=dp(20), shorten=True, halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)

        bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        bar.add_widget(_btn("New folder", self._ask_new))
        self.paste_btn = _btn("Paste", self.paste, disabled=True)
        bar.add_widget(self.paste_btn)
        bar.add_widget(_btn("Folder colour", lambda: self.colour(self.folder)))
        self.hidden_btn = _btn("Hidden: off", self.toggle_hidden)
        bar.add_widget(self.hidden_btn)
        self.body.add_widget(bar)

    def on_pre_enter(self, *a):
        self.refresh()

    # ── moving around ────────────────────────────────────────────────────
    def go(self, folder):
        folder = os.path.abspath(os.path.expanduser(folder.strip() or "~"))
        if not os.path.isdir(folder):
            self.status.text = "That folder isn't there."
            return
        self.folder = folder
        if self.search.text:
            self.search.text = ""          # refreshes
        else:
            self.refresh()
        self.sv.scroll_y = 1

    def send_out(self):
        return {"folder": self.folder}

    def up(self):
        self.go(os.path.dirname(self.folder))

    def _place(self, spinner, name):
        path = dict(core.places(shared_storage_root())).get(name)
        if path:
            spinner.text = "Places"
            self.go(path)

    def toggle_hidden(self):
        self.hidden = not self.hidden
        self.hidden_btn.text = "Hidden: on" if self.hidden else "Hidden: off"
        self.refresh()

    def _icon(self, path):
        own = icons.current_icon(path)
        if own:
            return own
        if self._plain is None:
            self._plain = icons.color_icon("#889096")
        return self._plain

    def refresh(self):
        self.path_in.text = self.folder
        self.rows.clear_widgets()
        try:
            entries, total = core.listing(self.folder, self.search.text, self.hidden)
        except OSError as e:
            self.status.text = f"Can't open this folder: {e.strerror or e}"
            return
        for name, path, is_dir, size in entries:
            row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(4))
            if is_dir:
                row.add_widget(Image(source=self._icon(path), size_hint_x=None, width=dp(36),
                                     fit_mode="contain"))
            else:
                ext = os.path.splitext(name)[1][1:5].upper() or "FILE"
                row.add_widget(Label(text=ext, size_hint_x=None, width=dp(36), font_size=sp(10),
                                     color=theme.MUTED))
            text = name if is_dir else f"{name}    ({core.human(size)})"
            main = _btn(text, lambda p=path, d=is_dir: self.tap(p, d), halign="left",
                        valign="middle", shorten=True, shorten_from="right")
            main.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
            row.add_widget(main)
            row.add_widget(_btn("...", lambda p=path, d=is_dir: self.actions(p, d),
                                size_hint_x=None, width=dp(44)))
            self.rows.add_widget(row)
        if not entries:
            self.status.text = "Nothing here."
        elif total > len(entries):
            self.status.text = f"Showing {len(entries)} of {total}. Search to find the rest."
        else:
            self.status.text = f"{total} item{'s' if total != 1 else ''}"

    # ── one item ─────────────────────────────────────────────────────────
    def tap(self, path, is_dir):
        if is_dir:
            self.go(path)
        else:
            self.open_in_srboli(path)

    def open_in_srboli(self, path):
        App.get_running_app()._open_external({
            "kind": "file", "path": path, "name": os.path.basename(path),
            "mime": mimetypes.guess_type(path)[0] or ""})

    def open_outside(self, path):
        try:
            _system_open(path)
        except Exception as e:
            message_popup("Open", f"Could not open it: {e}")

    def actions(self, path, is_dir):
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        items = [("Open", lambda: self.go(path))] if is_dir else [
            ("Open in Srboli", lambda: self.open_in_srboli(path))]
        items.append(("Open with the system app", lambda: self.open_outside(path)))
        if is_dir:
            items.append(("Folder colour", lambda: self.colour(path)))
        items += [("Rename", lambda: self._ask_rename(path)),
                  ("Copy", lambda: self.hold(path, move=False)),
                  ("Move", lambda: self.hold(path, move=True)),
                  ("Delete", lambda: self._ask_delete(path))]
        pop = Popup(title=os.path.basename(path), content=box, size_hint=(0.85, None),
                    height=dp(110 + 50 * len(items)))
        for text, cb in items + [("Cancel", lambda: None)]:
            box.add_widget(_btn(text, lambda cb=cb: (pop.dismiss(), cb())))
        pop.open()

    def colour(self, folder):
        """Hand the folder to Folder Colors."""
        app = App.get_running_app()
        app._open_route("folder_colors")

        def fill(dt, tries=[0]):
            if app.root.has_screen("folder_colors") and app.root.current == "folder_colors":
                app.root.get_screen("folder_colors").path_in.text = folder
            elif tries[0] < 50:
                tries[0] += 1
                Clock.schedule_once(fill, 0.1)

        Clock.schedule_once(fill, 0)

    # ── changing things ──────────────────────────────────────────────────
    def hold(self, path, move):
        self.clip = (path, move)
        self.paste_btn.disabled = False
        self.status.text = (f"{'Moving' if move else 'Copying'} {os.path.basename(path)}: "
                            "go to the folder and press Paste.")

    def paste(self):
        if not self.clip or self._busy:
            return
        (source, move), folder = self.clip, self.folder
        self._busy = True
        self.paste_btn.disabled = True
        self.status.text = "Working..."

        def work():
            try:
                core.paste(source, folder, move)
                error = None
            except (OSError, ValueError) as e:
                error = str(e)
            Clock.schedule_once(lambda dt: self._pasted(move, error), 0)

        threading.Thread(target=work, daemon=True).start()

    def _pasted(self, move, error):
        self._busy = False
        if error or not move:
            self.paste_btn.disabled = False
        else:
            self.clip = None
        self.refresh()
        if error:
            message_popup("Paste", error)

    def _ask_name(self, title, start, on_ok):
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        ti = TextInput(text=start, multiline=False, size_hint_y=None, height=dp(44))
        box.add_widget(ti)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        box.add_widget(row)
        pop = Popup(title=title, content=box, size_hint=(0.9, None), height=dp(190))

        def ok():
            pop.dismiss()
            try:
                on_ok(ti.text)
            except (OSError, ValueError) as e:
                message_popup(title, str(e))
            self.refresh()

        ti.bind(on_text_validate=lambda *a: ok())
        row.add_widget(_btn("OK", ok))
        row.add_widget(_btn("Cancel", pop.dismiss))
        pop.open()

    def _ask_new(self):
        self._ask_name("New folder", "", lambda n: core.new_folder(self.folder, n))

    def _ask_rename(self, path):
        self._ask_name("Rename", os.path.basename(path), lambda n: core.rename(path, n))

    def _ask_delete(self, path):
        confirm_popup("Delete", f"Delete {os.path.basename(path)}?", lambda: self.delete(path))

    def delete(self, path):
        try:
            where = core.delete(path)
        except OSError as e:
            message_popup("Delete", str(e))
            return
        self.refresh()
        self.status.text = f"Moved to {where}: {os.path.basename(path)}"
