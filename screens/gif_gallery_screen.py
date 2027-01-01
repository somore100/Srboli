# screens/gif_gallery_screen.py - GIF Gallery: your GIFs and stickers in one place. Tap one
# to copy, share or save it; "Flood my gallery" puts copies where every app's picture
# picker can see them, and Clean up takes them away again.
# The work is in core/gif_gallery_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import mimetypes
import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton

import app_data
from core import gif_gallery_core as core
from core import theme
from screens.scaffold import ToolScreen

PAGE = 24
GREEN = (0.2, 0.55, 0.2, 1)


def _phone():
    return "ANDROID_ARGUMENT" in os.environ


def _pictures():
    """The folder the gallery app reads."""
    if _phone():
        from core.android_storage import shared_storage_root
        return os.path.join(shared_storage_root(), "Pictures")
    return os.path.join(os.path.expanduser("~"), "Pictures")


def flood_folder():
    return os.path.join(_pictures(), core.FLOOD_NAME)


def _rescan(paths):
    """The phone's gallery learns of new files, and forgets deleted ones."""
    if _phone():
        from core.android_media import scan_file
        for path in paths:
            scan_file(path)


def _row(h=40):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


def _button(text, action, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: action())
    return b


class Tile(ButtonBehavior, BoxLayout):
    def __init__(self, entry, path, tapped, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, height=dp(124), **kw)
        self.entry = entry
        self.add_widget(Image(source=path, fit_mode="contain", anim_delay=-1))   # still: it is light
        name = Label(text=("* " if entry["favorite"] else "") + entry["name"], font_size=sp(11),
                     size_hint_y=None, height=dp(18), shorten=True, shorten_from="center",
                     halign="center", valign="middle")
        name.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.add_widget(name)
        self.bind(on_release=lambda *a: tapped(entry))


class GifGalleryScreen(ToolScreen):
    title = "GIF Gallery"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.lib = core.Library(app_data.subdir("gif_gallery"))
        self.shown, self._busy = PAGE, False

        row = _row()
        row.add_widget(_button("Add pictures", self.choose))
        row.add_widget(_button("Make one", self.open_maker, size_hint_x=None, width=dp(110)))
        self.body.add_widget(row)
        row = _row()
        self.search = TextInput(multiline=False, hint_text="search by name", font_size=sp(13))
        self.search.bind(text=lambda *a: self.redraw())
        self.favorites = ToggleButton(text="Favorites", font_size=sp(13),
                                      size_hint_x=None, width=dp(96))
        self.favorites.bind(state=lambda *a: self.redraw())
        self.sort = Spinner(text=core.SORTS[0], values=list(core.SORTS), font_size=sp(13),
                            size_hint_x=None, width=dp(106))
        self.sort.bind(text=lambda *a: self.redraw())
        for w in (self.search, self.favorites, self.sort):
            row.add_widget(w)
        self.body.add_widget(row)

        self.grid = GridLayout(cols=3, size_hint_y=None, spacing=dp(6))
        self.grid.bind(minimum_height=self.grid.setter("height"))
        self.grid.bind(width=lambda w, v: setattr(w, "cols", max(2, int(v // dp(124)))))
        scroll = ScrollView()
        scroll.add_widget(self.grid)
        self.body.add_widget(scroll)
        self.status = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                            height=dp(48), halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        row = _row(48)
        self.flood_btn = _button("Flood my gallery", self.flood, background_color=GREEN)
        self.clean_btn = _button("Clean up", self.cleanup)
        row.add_widget(self.flood_btn)
        row.add_widget(self.clean_btn)
        self.body.add_widget(row)
        self.redraw()

    def on_pre_enter(self, *a):
        self.redraw()

    def showing(self):
        return self.lib.items(self.search.text, self.favorites.state == "down", self.sort.text)

    def redraw(self):
        items = self.showing()
        self.grid.clear_widgets()
        for entry in items[:self.shown]:
            self.grid.add_widget(Tile(entry, self.lib.preview(entry, 320), self.open_item))
        if len(items) > self.shown:
            self.grid.add_widget(_button(f"Show more ({len(items) - self.shown})", self.more,
                                         size_hint_y=None, height=dp(124)))
        there = len(self.lib.in_gallery())
        self.clean_btn.text = f"Clean up ({there})" if there else "Clean up"
        self.clean_btn.disabled = self._busy or not there
        self.flood_btn.disabled = self._busy or not items
        filtered = self.search.text.strip() or self.favorites.state == "down"
        self.flood_btn.text = f"Flood these {len(items)}" if filtered else "Flood my gallery"
        if not self.lib.entries:
            self.status.text = "Nothing here yet. Add pictures, or make a GIF or sticker."
        elif there:
            self.status.text = (f"{there} copies are in your gallery, in the album "
                                f"\"{core.FLOOD_NAME}\". Clean up removes them.")
        else:
            self.status.text = f"{len(self.lib.entries)} saved. Tap one to use it."

    def more(self):
        self.shown += PAGE
        self.redraw()

    # -- adding ------------------------------------------------------------
    def add_paths(self, paths):
        added, twice, bad = self.lib.add(paths)
        self.redraw()
        note = f"Added {added}."
        if twice:
            note += f" {twice} already here."
        if bad:
            note += f" {bad} could not be added."
        self.status.text = note

    def add_path(self, path):                      # "Open with" and "Send to..."
        self.add_paths([path])

    def choose(self):
        start = _pictures()
        chooser = FileChooserIconView(path=start if os.path.isdir(start)
                                      else os.path.expanduser("~"), multiselect=True,
                                      filters=[lambda folder, name: core.is_picture_name(name)])
        box = BoxLayout(orientation="vertical")
        box.add_widget(chooser)
        pop = Popup(title="Pick GIFs, stickers or pictures", content=box, size_hint=(0.94, 0.94))

        def done():
            chosen = [p for p in chooser.selection if os.path.isfile(p)]
            if chosen:
                pop.dismiss()
                self.add_paths(chosen)
        box.add_widget(_button("Add them", done, size_hint_y=None, height=dp(44)))
        pop.open()

    def open_maker(self):
        app = App.get_running_app()
        if app is not None and hasattr(app, "_open_route"):
            app._open_route("sticker")
        self.status.text = "In the maker, use \"Send to...\" to put the result here."

    # -- one picture -------------------------------------------------------
    def open_item(self, entry):
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        pop = Popup(title=entry["name"], content=box, size_hint=(0.92, 0.94))
        box.add_widget(Image(source=self.lib.preview(entry, 1280), fit_mode="contain"))
        note = Label(text="", size_hint_y=None, height=dp(36), font_size=sp(12),
                     halign="center", valign="middle")
        note.bind(size=lambda w, v: setattr(w, "text_size", v))
        name = TextInput(text=entry["name"], multiline=False, size_hint_y=None, height=dp(40))

        def close_and(action):
            pop.dismiss()
            action()
            self.redraw()

        row = _row(46)
        row.add_widget(_button("Copy", lambda: setattr(note, "text", self.copy(entry))))
        if _phone():
            row.add_widget(_button("Share", lambda: setattr(note, "text", self.share(entry))))
        row.add_widget(_button("Download", lambda: setattr(note, "text", self.download(entry))))
        box.add_widget(row)
        row = _row()
        star = _button("Unfavorite" if entry["favorite"] else "Favorite",
                       lambda: close_and(lambda: self.lib.favorite(entry)))
        row.add_widget(star)
        row.add_widget(_button("Earlier", lambda: close_and(lambda: self.lib.move(entry, -1))))
        row.add_widget(_button("Later", lambda: close_and(lambda: self.lib.move(entry, 1))))
        box.add_widget(row)
        box.add_widget(name)
        row = _row()
        row.add_widget(_button("Rename", lambda: close_and(
            lambda: self.lib.rename(entry, name.text))))

        def delete():
            if delete_btn.text == "Delete":
                delete_btn.text = "Tap again to delete"
            else:
                close_and(lambda: self.lib.delete(entry))
        delete_btn = _button("Delete", delete)
        row.add_widget(delete_btn)
        row.add_widget(_button("Close", pop.dismiss))
        box.add_widget(row)
        box.add_widget(note)
        pop.open()
        return pop

    def _hand_to_phone(self, entry, clipboard):
        # other apps can only read what the gallery has: a flood copy, so Clean up removes it
        if self._busy:
            return "Wait for the flood to finish."
        self.lib.flood([entry], flood_folder())
        path = self.lib.copy_in_gallery(entry, flood_folder())
        if not path:
            return "It could not be prepared."
        from jnius import autoclass
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        autoclass("org.somore100.srboli.GifShare").send(
            activity, path, mimetypes.guess_type(path)[0] or "image/gif", clipboard)
        self.redraw()
        return "Opening..." if not clipboard else "Copying..."

    def copy(self, entry):
        self.lib.used(entry)
        try:
            if _phone():
                return self._hand_to_phone(entry, True)
            from core.file_clipboard import copy_file
            return copy_file(self.lib.path(entry))[1]
        except Exception as e:
            return f"Copy failed: {e}"

    def share(self, entry):
        self.lib.used(entry)
        try:
            return self._hand_to_phone(entry, False)
        except Exception as e:
            return f"Share failed: {e}"

    def download(self, entry):
        from core.export_core import export_dir
        try:
            path = self.lib.copy_out(entry, os.path.join(export_dir(), "Srboli"))
        except OSError as e:
            return f"Could not save: {e}"
        self.lib.used(entry)
        _rescan([path])
        return f"Saved to {path}"

    # -- flood -------------------------------------------------------------
    def flood(self):
        entries = self.showing()
        if self._busy or not entries:
            return

        def work():
            made = self.lib.flood(entries, flood_folder())
            return f"{len(made)} put in your gallery, album \"{core.FLOOD_NAME}\".", made
        self._run("Flooding...", work)

    def cleanup(self):
        if self._busy:
            return

        def work():
            removed, kept = self.lib.cleanup()
            note = f"Removed {len(removed)} from your gallery."
            if kept:
                note += f" Left {len(kept)} that changed since."
            return note, removed
        self._run("Cleaning up...", work)

    def _run(self, word, work):
        self._busy = True
        self.flood_btn.disabled = self.clean_btn.disabled = True
        self.status.text = word

        def run():
            try:
                note, changed = work()
            except Exception as e:
                note, changed = f"It failed: {e}", []

            def done(dt):
                _rescan(changed)
                self._busy = False
                self.redraw()
                self.status.text = note
            Clock.schedule_once(done)
        threading.Thread(target=run, daemon=True).start()
