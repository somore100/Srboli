# screens/file_explorer_screen.py - Srboli's own file browser: go through folders
# (with the icons Folder Colors gave them), open files in Srboli's tools, rename,
# copy, move and delete.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import mimetypes
import os
import subprocess
import sys
import threading
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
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
from core import locations
from core import folder_icons_core as icons
from core import theme
from core.android_storage import shared_storage_root
from screens.file_search_popup import FileSearch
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


HOLD = 0.55                 # press a row this long to start selecting (no keyboard needed)
ROWS_AT_ONCE = 24                   # about two screens of rows
SETTLE = 0.35                       # taps ignored just after another folder appears


class _Row(Button):
    """A file's button: a tap, or a long press."""

    def __init__(self, on_tap, on_hold, **kw):
        super().__init__(**kw)
        self._on_tap, self._on_hold = on_tap, on_hold
        self._timer, self._held = None, False
        self.bind(on_release=self._released)

    def _released(self, *a):
        if self._held:
            self._held = False
        else:
            self._on_tap()

    def _long(self, dt):
        if dt > HOLD + 0.2:
            # the app was busy: the finger may already be up and its news still waiting
            self._timer = Clock.schedule_once(self._long, 0.1)
            return
        self._timer, self._held = None, True
        self._on_hold()

    def _stop(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos) and not getattr(touch, "is_mouse_scrolling", False):
            self._held = False
            self._timer = Clock.schedule_once(self._long, HOLD)
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self._timer is not None and (not self.collide_point(*touch.pos)
                                        or abs(touch.y - touch.oy) > dp(10)):
            self._stop()
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        self._stop()
        return super().on_touch_up(touch)


class _Rows(BoxLayout):
    """The list. Just after another folder appears, a tap was meant for the old one."""

    ready_at = 0.0

    def on_touch_down(self, touch):
        if (time.monotonic() < self.ready_at and self.collide_point(*touch.pos)
                and not getattr(touch, "is_mouse_scrolling", False)):
            return True
        return super().on_touch_down(touch)


class FileExplorerScreen(ToolScreen):
    title = "File Explorer"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.folder = shared_storage_root()
        self.clip = None                  # (paths, move?)
        self.selected, self.anchor = [], None
        self._rows, self._order = {}, []  # path -> its button, and the order shown
        self.hidden = False
        self._busy = False
        self._plain = None
        self._fill = None                 # rows still being added, a few per frame
        self._shown = None                # the folder on screen

        nav = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        nav.add_widget(_btn("Up", self.up, size_hint_x=None, width=dp(56)))
        self.path_in = TextInput(multiline=False, font_size=sp(12))
        self.path_in.bind(on_text_validate=lambda *a: self.go(self.path_in.text))
        nav.add_widget(self.path_in)
        self.places = Spinner(text="Places", size_hint_x=None, width=dp(96), font_size=sp(12),
                              values=[n for n, _p in self._places()])
        self.places.bind(text=self._place)
        nav.add_widget(self.places)
        self.body.add_widget(nav)

        self.search = TextInput(hint_text="Search this folder", multiline=False,
                                size_hint_y=None, height=dp(38), font_size=sp(13))
        self.search.bind(text=lambda *a: self.refresh())
        find = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(6))
        find.add_widget(self.search)
        find.add_widget(_btn("Advanced search", self.deep_search, size_hint_x=None, width=dp(124),
                             font_size=sp(12)))
        self.body.add_widget(find)

        sv = ScrollView(do_scroll_x=False)
        self.rows = _Rows(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.rows.bind(minimum_height=self.rows.setter("height"))
        sv.add_widget(self.rows)
        self.sv = sv
        self.body.add_widget(sv)

        # shown only while something is selected
        self.pick_bar = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(84),
                                  spacing=dp(4))
        top = BoxLayout(spacing=dp(4))
        self.pick_label = Label(font_size=sp(12))
        top.add_widget(self.pick_label)
        top.add_widget(_btn("Open in Srboli", self.open_selected, font_size=sp(12),
                            background_color=theme.ACCENT))
        self.pick_bar.add_widget(top)
        picked_row = BoxLayout(spacing=dp(4))
        self.pick_bar.add_widget(picked_row)
        for text, cb in (("All", self.select_all), ("Copy", lambda: self.hold_selected(False)),
                         ("Move", lambda: self.hold_selected(True)),
                         ("Rename", self.rename_selected),
                         ("Delete", self._ask_delete_selected), ("Cancel", self.clear_selection)):
            picked_row.add_widget(_btn(text, cb, font_size=sp(12)))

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
        self.places.values = [n for n, _p in self._places()]   # something may be plugged in
        self.refresh()

    def on_enter(self, *a):
        Window.bind(on_key_down=self._key)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._key)

    def _key(self, window, key, scancode, codepoint, modifiers):
        if self.search.focus or self.path_in.focus:
            return False
        if key == 97 and ("ctrl" in modifiers or "meta" in modifiers):
            self.select_all()
            return True
        if key == 27 and self.selected:
            self.clear_selection()
            return True
        return False

    # ── several at once ──────────────────────────────────────────────────
    def toggle(self, path):
        if path in self.selected:
            self.selected.remove(path)
        else:
            self.selected.append(path)
        self.anchor = path
        self._mark_selection()

    def select_range(self, path):
        """Everything from the last one picked to this one."""
        for p in core.span(self._order, self.anchor, path):
            if p not in self.selected:
                self.selected.append(p)
        if self.anchor not in self._order:
            self.anchor = path
        self._mark_selection()

    def select_all(self):
        self.selected = list(self._order)
        self._mark_selection()

    def clear_selection(self):
        self.selected, self.anchor = [], None
        self._mark_selection()

    def _mark_selection(self):
        for path, button in self._rows.items():
            button.background_color = theme.ACCENT if path in self.selected else self._normal
        self.pick_label.text = f"{len(self.selected)} picked"
        if self.selected and self.pick_bar.parent is None:
            self.body.add_widget(self.pick_bar,
                                 index=self.body.children.index(self.status) + 1)
        elif not self.selected and self.pick_bar.parent is not None:
            self.body.remove_widget(self.pick_bar)

    def press(self, path, is_dir):
        """A row was tapped: Shift picks a range, Ctrl one more; while picking, a plain
        tap picks or unpicks; otherwise it opens."""
        held = getattr(Window, "modifiers", None) or []
        if "shift" in held:
            self.select_range(path)
        elif "ctrl" in held or "meta" in held or self.selected:
            self.toggle(path)
        else:
            self.anchor = path
            self.tap(path, is_dir)

    def long_press(self, path):
        if self.selected:
            self.select_range(path)
        else:
            self.toggle(path)

    # ── moving around ────────────────────────────────────────────────────
    def _places(self):
        return core.places(shared_storage_root()) + locations.devices()

    def go(self, folder):
        local = locations.resolve(folder)
        if local is None:
            self.status.text = locations.why_not(folder.strip())
            return
        folder = os.path.abspath(os.path.expanduser(local or "~"))
        if not os.path.isdir(folder):
            self.status.text = "That folder isn't there."
            return
        if folder != self.folder:
            self.selected, self.anchor = [], None
        self.folder = folder
        if self.search.text:
            self.search.text = ""          # refreshes
        else:
            self.refresh()
        self.sv.scroll_y = 1

    def send_out(self):
        files = [p for p in self.selected if os.path.isfile(p)]
        return {"files": files} if files else {"folder": self.folder}

    def up(self):
        self.go(os.path.dirname(self.folder))

    def _place(self, spinner, name):
        path = dict(self._places()).get(name)
        if path:
            spinner.text = "Places"
            self.go(path)

    def deep_search(self):
        """By name, contents, size and date, in this folder and all inside it."""
        popup = FileSearch(self.folder, self.search.text, on_open=self.open_in_srboli,
                           on_show=self.go)
        popup.open()
        return popup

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
        """The first screenful at once, the rest a few per frame: a folder of hundreds
        must not hold up the taps and the scrolling."""
        self.path_in.text = self.folder
        if self._fill is not None:
            self._fill.cancel()
            self._fill = None
        self.rows.clear_widgets()
        self._rows, self._order = {}, []
        try:
            entries, total = core.listing(self.folder, self.search.text, self.hidden)
        except OSError as e:
            self.status.text = f"Can't open this folder: {e.strerror or e}"
            return
        self._order = [path for _name, path, _d, _size in entries]
        # never act on something that is no longer in view (searched away, deleted)
        shown = set(self._order)
        self.selected = [p for p in self.selected if p in shown]
        waiting = list(entries)

        def add(*a):
            for entry in waiting[:ROWS_AT_ONCE]:
                self._add_row(*entry)
            del waiting[:ROWS_AT_ONCE]
            if not waiting:
                self._fill = None
            return bool(waiting)

        if add():
            self._fill = Clock.schedule_interval(add, 0)
        if not entries:
            self.status.text = "Nothing here."
        elif total > len(entries):
            self.status.text = f"Showing {len(entries)} of {total}. Search to find the rest."
        else:
            self.status.text = f"{total} item{'s' if total != 1 else ''}"
        self._mark_selection()
        if self.folder != self._shown:          # taps queued while it loaded are dropped
            if self._shown is not None:
                self.rows.ready_at = time.monotonic() + SETTLE
            self._shown = self.folder

    def _add_row(self, name, path, is_dir, size):
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(4))
        if is_dir:
            row.add_widget(Image(source=self._icon(path), size_hint_x=None, width=dp(36),
                                 fit_mode="contain"))
        else:
            ext = os.path.splitext(name)[1][1:5].upper() or "FILE"
            row.add_widget(Label(text=ext, size_hint_x=None, width=dp(36), font_size=sp(10),
                                 color=theme.MUTED))
        text = name if is_dir else f"{name}    ({core.human(size)})"
        main = _Row(lambda p=path, d=is_dir: self.press(p, d),
                    lambda p=path: self.long_press(p), text=text, font_size=sp(13),
                    halign="left", valign="middle", shorten=True, shorten_from="right")
        self._normal = list(main.background_color)
        if path in self.selected:
            main.background_color = theme.ACCENT
        self._rows[path] = main
        main.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
        row.add_widget(main)
        row.add_widget(_btn("...", lambda p=path, d=is_dir: self.actions(p, d),
                            size_hint_x=None, width=dp(44)))
        self.rows.add_widget(row)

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

    def open_selected(self):
        """The picked files together: several videos, songs or pictures in one go."""
        files = [p for p in self.selected if os.path.isfile(p)]
        if not files:
            self.status.text = "Pick one or more files (not folders)."
            return
        first = files[0]
        App.get_running_app()._open_external({
            "kind": "file", "path": first, "name": os.path.basename(first),
            "mime": mimetypes.guess_type(first)[0] or "", "more": files[1:]})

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
    def hold(self, paths, move):
        paths = [paths] if isinstance(paths, str) else list(paths)
        self.clip = (paths, move)
        self.paste_btn.disabled = False
        what = os.path.basename(paths[0]) if len(paths) == 1 else f"{len(paths)} items"
        self.status.text = (f"{'Moving' if move else 'Copying'} {what}: "
                            "go to the folder and press Paste.")

    def hold_selected(self, move):
        chosen = list(self.selected)
        self.clear_selection()
        if chosen:
            self.hold(chosen, move)

    def paste(self):
        if not self.clip or self._busy:
            return
        (sources, move), folder = self.clip, self.folder
        self._busy = True
        self.paste_btn.disabled = True
        self.status.text = "Working..."

        def work():
            failed, errors = [], []
            for source in sources:
                try:
                    core.paste(source, folder, move)
                except (OSError, ValueError) as e:
                    failed.append(source)
                    errors.append(f"{os.path.basename(source)}: {e}")
            Clock.schedule_once(lambda dt: self._pasted(move, failed, errors), 0)

        threading.Thread(target=work, daemon=True).start()

    def _pasted(self, move, failed, errors):
        self._busy = False
        if move:                            # what could not be moved can be tried again
            self.clip = (failed, move) if failed else None
        self.paste_btn.disabled = self.clip is None
        self.refresh()
        if errors:
            message_popup("Paste", "\n".join(errors[:6]))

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

    def rename_selected(self):
        """Search and replace, numbering and more for the picked files, with a preview."""
        names = [os.path.basename(p) for p in self.selected if os.path.isfile(p)]
        if not names:
            self.status.text = "Renaming several at once works on files, not folders."
            return None
        from screens.bulk_rename_screen import BulkRenamePanel
        panel = BulkRenamePanel()
        panel.set_folder(self.folder, only=names)
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
        box.add_widget(panel)
        close = Button(text="Close", size_hint_y=None, height=dp(42))
        box.add_widget(close)
        pop = Popup(title="Rename picked files", content=box, size_hint=(0.96, 0.96))
        close.bind(on_release=lambda *a: pop.dismiss())
        pop.bind(on_dismiss=lambda *a: (self.clear_selection(), self.refresh()))
        pop.panel = panel
        pop.open()
        return pop

    def _ask_delete_selected(self):
        chosen = list(self.selected)
        if chosen:
            confirm_popup("Delete", f"Delete {len(chosen)} item{'s' if len(chosen) != 1 else ''}?",
                          lambda: self.delete_many(chosen))

    def delete_many(self, paths):
        done, errors, where = 0, [], ""
        for path in paths:
            try:
                where = core.delete(path)
                done += 1
            except OSError as e:
                errors.append(f"{os.path.basename(path)}: {e}")
        self.clear_selection()
        self.refresh()
        if done:
            self.status.text = f"Moved {done} to {where}."
        if errors:
            message_popup("Delete", "\n".join(errors[:6]))

    def delete(self, path):
        try:
            where = core.delete(path)
        except OSError as e:
            message_popup("Delete", str(e))
            return
        self.refresh()
        self.status.text = f"Moved to {where}: {os.path.basename(path)}"
