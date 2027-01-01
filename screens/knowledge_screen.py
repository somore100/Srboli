# screens/knowledge_screen.py - Knowledge Index: pick an index, browse or search its
# entries, read one (pictures, stats, your notes), edit it, and chart a field.
# The work is in core/knowledge_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import sys
import tempfile
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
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
from kivy.uix.widget import Widget

import app_data
from core import knowledge_core as core
from core import theme, web_import
from screens.dialogs import confirm_popup
from screens.scaffold import ToolScreen

PAGE = 40
_APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _shipped_levels():
    """The Backrooms file to start from: the one the old Backrooms Guide was pointed
    at, else the one that ships with the app."""
    saved = os.path.join(os.path.expanduser("~"), ".srboli_backrooms_path.txt")
    try:
        with open(saved, encoding="utf-8") as f:
            path = f.read().strip()
        if os.path.isfile(path):
            return path
    except (OSError, UnicodeDecodeError):
        pass
    for base in (_APP_ROOT, os.path.join(_APP_ROOT, "screens"), getattr(sys, "_MEIPASS", "")):
        path = os.path.join(base, "backrooms_data.json")
        if base and os.path.isfile(path):
            return path
    return None


def _row(h=42):
    return BoxLayout(size_hint_y=None, height=dp(h), spacing=dp(6))


def _button(text, action, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: action())
    return b


def _label(text, size=13, **kw):
    """Text that wraps, as tall as it needs. Never markup: it may come from a file."""
    kw.setdefault("halign", "left")
    lbl = Label(text=text, font_size=sp(size), size_hint_y=None, valign="top", **kw)
    lbl.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
             texture_size=lambda w, v: setattr(w, "height", v[1]))
    return lbl


def _input(text="", hint="", lines=1):
    box = TextInput(text=text, hint_text=hint, multiline=lines > 1, font_size=sp(13),
                    size_hint_y=None, height=dp(40 if lines == 1 else 22 * lines))
    if lines > 1 and text:
        # long text would open at its end: go to the top once the box has its width
        Clock.schedule_once(lambda dt: setattr(box, "cursor", (0, 0)), 0.1)
    return box


def _thumbnail(path):
    """A small texture of a picture file whose name says nothing about its kind."""
    from PIL import Image as Picture
    with Picture.open(path) as im:
        im.thumbnail((480, 480))
        im = im.convert("RGBA")
    texture = Texture.create(size=im.size, colorfmt="rgba")
    texture.blit_buffer(im.tobytes(), colorfmt="rgba", bufferfmt="ubyte")
    texture.flip_vertical()
    return texture


class Bar(Widget):
    """A horizontal bar filled to `share` of its width."""

    def __init__(self, share, **kw):
        kw.setdefault("size_hint_y", None)
        kw.setdefault("height", dp(8))
        super().__init__(**kw)
        self.share = max(0.0, min(1.0, share))
        with self.canvas:
            Color(1, 1, 1, 0.12)
            self._back = Rectangle()
            Color(0.35, 0.7, 1, 1)
            self._fill = Rectangle()
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *a):
        self._back.pos = self._fill.pos = self.pos
        self._back.size = self.size
        self._fill.size = (self.width * self.share, self.height)


class KnowledgeScreen(ToolScreen):
    title = "Knowledge Index"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.lib = core.Library(app_data.subdir("knowledge"))
        self.lib.seed(_shipped_levels())
        self.index = self.entry = self._unsaved = None
        self.shown, self._up = PAGE, None
        self._job, self._temp = 0, None     # the web fetch being waited for, its pictures
        self.show_home()

    # -- moving around ---------------------------------------------------
    def _flush(self, *a):
        if self._unsaved is not None:
            index, self._unsaved = self._unsaved, None
            self.lib.save(index)

    def on_leave(self, *a):
        self._flush()

    def go_back(self, *a):
        if self._up:
            self._up()
        else:
            super().go_back()

    def _page_of(self, up, heading):
        """Clear the screen for a page; returns the column that scrolls."""
        self._up = up
        self._flush()                                # notes still waiting for the timer
        self._job += 1                               # a fetch in progress is no longer wanted
        self._drop_temp()
        self.body.clear_widgets()
        self.title_label.text = f"[b]{self.title}[/b]"
        head = Label(text=heading, font_size=sp(15), size_hint_y=None, height=dp(26),
                     halign="left", valign="middle", shorten=True, bold=True,
                     color=(0.7, 0.9, 1, 1))
        head.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(head)
        column = GridLayout(cols=1, size_hint_y=None, spacing=dp(6))
        column.bind(minimum_height=column.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(column)
        self.body.add_widget(scroll)
        self.status = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                            height=dp(34), halign="left", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.scroll = scroll
        return column

    def _actions(self, *buttons):
        row = _row(46)
        for b in buttons:
            row.add_widget(b)
        self.body.add_widget(row)
        return row

    # -- all the indexes -------------------------------------------------
    def show_home(self, note=""):
        self.index = self.entry = None
        column = self._page_of(None, "Your indexes")
        indexes = self.lib.indexes()
        for index in indexes:
            n = len(index["entries"])
            column.add_widget(_button(
                f"{index['name']}   ({n} entr{'y' if n == 1 else 'ies'})",
                lambda i=index["id"]: self.open_index(i),
                size_hint_y=None, height=dp(56), font_size=sp(14)))
        if not indexes:
            column.add_widget(_label("No indexes yet. Make one, or import a file."))
        self.status.text = note
        self._actions(_button("New index", self.show_details),
                      _button("Import file", lambda: self.pick(
                          "Pick an index or JSON file", (core.EXPORT_EXT, ".json"),
                          self.import_file)))

    def import_file(self, path):
        try:
            index = self.lib.import_file(path)
        except ValueError as e:
            self.show_home(str(e))
            return
        self.open_index(index["id"])

    def show_details(self):
        """A new index, or the name and fields of the open one."""
        index = self.index
        column = self._page_of(self.show_index if index else self.show_home,
                               "Index options" if index else "New index")
        column.add_widget(_label("Name"))
        name = _input(index["name"] if index else "", "Weapons")
        column.add_widget(name)
        column.add_widget(_label("Stat fields every entry has, separated by commas"))
        fields = _input(", ".join(index["fields"]) if index else "",
                        "Damage, Ammo, Range")
        column.add_widget(fields)
        self.name_input, self.fields_input = name, fields
        others = {} if index else {i["name"]: i["fields"] for i in self.lib.indexes()
                                   if i["fields"]}
        if others:
            self.copy_from = Spinner(text="Copy fields from...", values=list(others),
                                     size_hint_y=None, height=dp(40), font_size=sp(13))

            def copy(w, chosen):
                if chosen in others:
                    fields.text = ", ".join(others[chosen])
            self.copy_from.bind(text=copy)
            column.add_widget(self.copy_from)

        def save():
            if index:
                gone = self.lib.lost_fields(index, core.field_list(fields.text))

                def apply():
                    self.lib.set_details(index, name.text, core.field_list(fields.text))
                    self.show_index()
                if gone:
                    confirm_popup("Remove fields?", "Their values are lost:\n" + ", ".join(gone),
                                  apply, "Remove")
                else:
                    apply()
                return
            try:
                made = self.lib.create(name.text, core.field_list(fields.text))
            except ValueError as e:
                self.status.text = str(e)
                return
            self.open_index(made["id"])

        if index:
            from core.export_core import export_dir

            def export(write):
                try:
                    path = write(index, os.path.join(export_dir(), "Srboli"))
                except OSError as e:
                    self.status.text = f"Could not save: {e}"
                    return
                self.status.text = f"Saved to {path}"

            def delete():
                self.lib.delete(index["id"])
                self.show_home(f"Deleted {index['name']}.")
            for text, write in (("Export with pictures", self.lib.export),
                                ("Export as JSON", self.lib.export_json),
                                ("Export as table (CSV)", self.lib.export_csv)):
                column.add_widget(_button(text, lambda w=write: export(w), size_hint_y=None,
                                          height=dp(44)))
            column.add_widget(_button("Delete this index", lambda: confirm_popup(
                "Delete index?", f"{index['name']} and its pictures will be deleted.", delete),
                size_hint_y=None, height=dp(44)))
        self._actions(_button("Save", save))

    # -- one index -------------------------------------------------------
    def open_index(self, index_id):
        self.index = self.lib.load(index_id)
        self.query, self.shown = "", PAGE
        self.show_index()

    def show_index(self):
        if self.index is None:
            return self.show_home()
        self.entry = None
        column = self._page_of(self.show_home, self.index["name"])
        self.search_input = _input(self.query, "search names, stats, text and notes")
        self.body.add_widget(self.search_input, index=2)      # above the list
        self.list_column = column
        self._pending = Clock.create_trigger(self._fill_list, 0.25)

        def typed(w, text):
            self.query, self.shown = text, PAGE
            self._pending()
        self.search_input.bind(text=typed)
        self._actions(_button("Add entry", lambda: self.show_editor(None)),
                      _button("From web", self.show_web),
                      _button("Charts", self.show_charts),
                      _button("Options", self.show_details))
        self._fill_list()

    def _fill_list(self, *a):
        if self.index is None or self.entry is not None:
            return
        found = self.lib.search(self.index, self.query)
        column = self.list_column
        column.clear_widgets()
        for entry in found[:self.shown]:
            row = _row(56)
            if entry["images"]:
                row.add_widget(Image(source=self.lib.image_path(self.index, entry["images"][0]),
                                     size_hint_x=None, width=dp(56), fit_mode="contain",
                                     anim_delay=-1))
            b = _button(entry["title"], lambda e=entry: self.show_entry(e), halign="left",
                        valign="middle", shorten=True)
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
            row.add_widget(b)
            column.add_widget(row)
        if len(found) > self.shown:
            def more():
                self.shown += PAGE
                self._fill_list()
            column.add_widget(_button(f"Show more ({len(found) - self.shown})", more,
                                      size_hint_y=None, height=dp(44)))
        total = len(self.index["entries"])
        self.status.text = (f"{len(found)} of {total}" if self.query.strip()
                            else f"{total} entries" if total else "Nothing here yet.")

    # -- one entry -------------------------------------------------------
    def show_entry(self, entry):
        self.entry = entry
        index = self.index
        column = self._page_of(self.show_index, entry["title"])
        for name in entry["images"]:
            column.add_widget(Image(source=self.lib.image_path(index, name), fit_mode="contain",
                                    size_hint_y=None, height=dp(220)))
        for field in index["fields"]:
            value = entry["values"].get(field, "")
            if not value:
                continue
            column.add_widget(_label(f"{field}: {value}"))
            n, best = core.number(value), self.lib.best(index, field)
            if n is not None and n >= 0 and best:
                column.add_widget(Bar(n / best))
        # in paragraphs: one very tall label would not fit in a texture
        for part in entry["text"].split("\n\n"):
            for start in range(0, len(part.strip()), 3000):
                column.add_widget(_label(part.strip()[start:start + 3000]))
        if entry["source"]:
            column.add_widget(_label(f"Source: {entry['source']}", 11))
        column.add_widget(_label("Your notes"))
        self.notes = _input(entry["notes"], "anything you want to remember", lines=5)
        save_soon = Clock.create_trigger(self._flush, 1.0)

        def typed(w, text):
            entry["notes"] = text
            self._unsaved = index
            save_soon()
        self.notes.bind(text=typed, focus=lambda w, focused: focused or self._flush())
        column.add_widget(self.notes)
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 1), 0)

        def delete():
            self.lib.delete_entry(index, entry)
            self.show_index()
        self._actions(_button("Edit", lambda: self.show_editor(entry)),
                      _button("Add picture", lambda: self.pick(
                          "Pick a picture", core.PICTURES, self.add_picture)),
                      _button("Delete", lambda: confirm_popup(
                          "Delete entry?", entry["title"][:80], delete)))

    def add_picture(self, path):
        try:
            self.lib.add_image(self.index, self.entry, path)
        except (ValueError, OSError) as e:
            self.status.text = str(e)
            return
        self.show_entry(self.entry)

    def show_editor(self, entry):
        index = self.index
        back = (lambda: self.show_entry(entry)) if entry else self.show_index
        column = self._page_of(back, "Edit entry" if entry else "New entry")
        column.add_widget(_label("Name"))
        self.title_input = _input(entry["title"] if entry else "")
        column.add_widget(self.title_input)
        self.value_inputs = {}
        for field in index["fields"]:
            column.add_widget(_label(field))
            box = _input(entry["values"].get(field, "") if entry else "")
            self.value_inputs[field] = box
            column.add_widget(box)
        column.add_widget(_label("Description"))
        self.text_input = _input(entry["text"] if entry else "", lines=8)
        column.add_widget(self.text_input)
        for name in list(entry["images"]) if entry else []:
            row = _row(72)
            row.add_widget(Image(source=self.lib.image_path(index, name), fit_mode="contain"))

            def remove(name=name, row=row):
                self.lib.remove_image(index, entry, name)
                column.remove_widget(row)
            row.add_widget(_button("Remove picture", remove, size_hint_x=None, width=dp(140)))
            column.add_widget(row)
        self._actions(_button("Save", lambda: self.save_entry(entry)))

    def save_entry(self, entry):
        title = self.title_input.text.strip()
        if not title:
            self.status.text = "Give it a name."
            return
        values = {f: w.text.strip() for f, w in self.value_inputs.items()}
        if entry is None:
            entry = self.lib.add_entry(self.index, title, values=values,
                                       text=self.text_input.text)
        else:
            entry.update(title=title, values=values, text=self.text_input.text)
            self.lib.save(self.index)
        self.show_entry(entry)

    # -- from a web page -------------------------------------------------
    def show_web(self, url=""):
        column = self._page_of(self.show_index, "Add from a web page")
        column.add_widget(_label("Paste the link of one page. You can trim what was "
                                 "found before saving; it is then kept on this device."))
        self.url_input = _input(url, "https://...")
        self.url_input.bind(on_text_validate=lambda w: self.fetch_page())
        column.add_widget(self.url_input)
        self._actions(_button("Paste", self.paste), _button("Fetch", self.fetch_page))

    def paste(self):
        from kivy.core.clipboard import Clipboard
        self.url_input.text = (Clipboard.paste() or "").strip()

    def fetch_page(self):
        url = self.url_input.text
        self._job += 1
        job = self._job
        self._drop_temp()
        folder = self._temp = tempfile.mkdtemp(prefix="srboli-web-")
        self.status.text = "Reading the page..."

        def run():
            try:
                page = web_import.fetch(url)
                pictures = web_import.fetch_pictures(page["pictures"], folder)
                result, error = (page, pictures), None
            except (web_import.WebError, OSError) as e:
                result, error = None, str(e)
            except Exception as e:                     # a page nobody foresaw
                result, error = None, f"Couldn't read that page ({e})."
            Clock.schedule_once(lambda dt: self.fetched(job, folder, result, error), 0)
        threading.Thread(target=run, daemon=True).start()

    def fetched(self, job, folder, result, error):
        if job != self._job:                           # the person moved on
            shutil.rmtree(folder, ignore_errors=True)
        elif error:
            self.status.text = error
        else:
            self.show_preview(*result)

    def _drop_temp(self):
        if self._temp:
            shutil.rmtree(self._temp, ignore_errors=True)
            self._temp = None

    def show_preview(self, page, pictures):
        """What the page gave, to trim before it becomes an entry."""
        index = self.index
        folder, self._temp = self._temp, None          # _page_of must not delete them yet
        column = self._page_of(lambda: self.show_web(page["source"]), "Check before saving")
        self._temp = folder
        column.add_widget(_label("Name"))
        self.title_input = _input(page["title"])
        column.add_widget(self.title_input)
        self.value_inputs = {}
        for field, value in web_import.match_fields(index["fields"], page["facts"]).items():
            column.add_widget(_label(field))
            box = self.value_inputs[field] = _input(value)
            column.add_widget(box)
        if page["facts"]:
            column.add_widget(_label("Found on the page, to copy from:", color=theme.MUTED))
            column.add_widget(_label("\n".join(f"{a}: {b}" for a, b in page["facts"])[:3000], 12))
        column.add_widget(_label("Text (delete what you don't want)"))
        self.text_input = _input(page["text"], lines=12)
        column.add_widget(self.text_input)
        self.keep = {}
        for path in pictures:
            row = _row(110)
            # the temporary files have no picture ending, so Kivy needs the bytes
            shown = Image(fit_mode="contain", texture=_thumbnail(path))
            row.add_widget(shown)
            button = Button(text="Keep", size_hint_x=None, width=dp(96), font_size=sp(13))

            def toggle(b, path=path):
                self.keep[path] = not self.keep[path]
                b.text = "Keep" if self.keep[path] else "Skip"
                b.opacity = 1 if self.keep[path] else 0.5
            self.keep[path] = True
            button.bind(on_release=toggle)
            row.add_widget(button)
            column.add_widget(row)
        column.add_widget(_label(f"Source: {page['source']}", 11))
        Clock.schedule_once(lambda dt: setattr(self.scroll, "scroll_y", 1), 0)
        self._actions(_button("Save entry", lambda: self.save_web(page["source"])))

    def save_web(self, source):
        title = self.title_input.text.strip()
        if not title:
            self.status.text = "Give it a name."
            return
        entry = self.lib.add_entry(
            self.index, title, text=self.text_input.text, source=source,
            values={f: w.text.strip() for f, w in self.value_inputs.items()})
        for path, wanted in self.keep.items():
            if wanted:
                try:
                    self.lib.add_image(self.index, entry, path)
                except (ValueError, OSError) as e:
                    print(f"Knowledge Index: {e}")
        self.show_entry(entry)

    # -- charts ----------------------------------------------------------
    def show_charts(self):
        index = self.index
        column = self._page_of(self.show_index, f"{index['name']}: charts")
        if not index["fields"] or not index["entries"]:
            column.add_widget(_label("Charts need stat fields and entries that fill them. "
                                     "Add fields under Options."))
            return
        spinner = Spinner(text=index["fields"][0], values=index["fields"], size_hint_y=None,
                          height=dp(40), font_size=sp(13))
        self.body.add_widget(spinner, index=2)                # under the heading

        def draw(*a):
            column.clear_widgets()
            kind, rows = self.lib.chart(index, spinner.text)
            top = max((abs(v) for _n, v in rows), default=0) or 1
            for name, value in rows:
                line = _row(22)
                title = Label(text=name, font_size=sp(12), halign="left", valign="middle",
                              shorten=True)
                title.bind(size=lambda w, v: setattr(w, "text_size", v))
                line.add_widget(title)
                line.add_widget(Label(text=f"{value:g}", font_size=sp(12), size_hint_x=None,
                                      width=dp(64)))
                column.add_widget(line)
                column.add_widget(Bar(abs(value) / top))
            self.status.text = ("Biggest first" if kind == "numbers"
                                else "How many entries have each value")
            if not rows:
                self.status.text = "No entry fills this field yet."
        self.chart_field = spinner
        spinner.bind(text=draw)
        draw()

    # -- files -----------------------------------------------------------
    def pick(self, title, endings, chosen):
        from core.android_storage import shared_storage_root
        chooser = FileChooserIconView(
            path=shared_storage_root(),
            filters=[lambda folder, name: name.lower().endswith(tuple(endings))])
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(chooser)
        pop = Popup(title=title, content=box, size_hint=(0.94, 0.94))

        def done():
            files = [p for p in chooser.selection if os.path.isfile(p)]
            if files:
                pop.dismiss()
                chosen(files[0])
        row = _row(46)
        row.add_widget(_button("Use it", done))
        row.add_widget(_button("Cancel", pop.dismiss))
        box.add_widget(row)
        pop.open()
        return pop
