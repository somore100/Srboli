# screens/send_to.py - "Send to...": hand what one tool has (files, text or a folder)
# straight to another, without looking for it again. Nothing runs there until the user
# presses it. A screen offers its things with a send_out() method returning a dict with
# any of "files" (list), "text" and "folder".
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import gif_gallery_core, open_with_core
from screens.registry import not_here

PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff")


def _removed():
    try:
        from screens.settings_screen import load_settings
        return set(load_settings().get("removed", []))
    except Exception:
        return set()


def targets(paths, exclude=""):
    """[(route, action, button text)] for these files, best first."""
    paths = [p for p in paths if os.path.isfile(p)]
    if not paths:
        return []
    per_file = [open_with_core.choices(
        {"kind": "file", "path": p, "name": os.path.basename(p)}, os.path.getsize(p))
        for p in paths]
    if len(paths) == 1:
        out = per_file[0]
    else:                                   # only what takes a whole list
        out = [c for c in per_file[0] if c[0] == "converter" and all(c in f for f in per_file)]
    if all(p.lower().endswith(PICTURES) for p in paths):
        out = [("image_tools", "add_list", "Shrink, resize or upscale")] + out
    if len(paths) == 1 and paths[0].lower().endswith(PICTURES):
        out = out + [("drawing", "add_pictures", "Draw on it")]
    if all(p.lower().endswith(gif_gallery_core.EXTENSIONS) for p in paths):
        out = out + [("gif_gallery", "add_list", "Keep in GIF Gallery")]
    out = out + [("volumes", "add_files", "Split into volumes"),
                 ("device_share", "add_files", "Send to another device")]
    gone = _removed()
    return [c for c in out if c[0] != exclude and c[0] not in gone and not not_here(c[0])]


def _allowed(options, exclude):
    gone = _removed()
    return [c for c in options if c[0] != exclude and c[0] not in gone and not not_here(c[0])]


TEXT_TARGETS = [
    ("text_editor", "text", "Open in Text Editor"),
    ("text_workbench", "text", "Work on it in Text Workbench"),
    ("compressor", "text", "Shrink it in Text Compressor"),
    ("script_mode", "text", "Copy it in chunks"),
    ("speech", "text", "Read it aloud"),
    ("device_share", "text", "Send to another device"),
    ("learn", "text", "Make a course from it (needs AI)"),
]
FOLDER_TARGETS = [
    ("explorer", "folder", "Open it in File Explorer"),
    ("disk_space", "folder", "See what fills it"),
    ("file_sorter", "folder", "Sort it with File Rules"),
    ("backup", "folder", "Back it up"),
    ("sync", "folder", "Sync it to another folder"),
    ("fast_transfer", "folder", "Copy it (Fast Copy)"),
    ("gallery", "folder", "Sort its photos"),
    ("volumes", "folder", "Split it into volumes"),
    ("image_tools", "folder", "Work on its pictures"),
    ("converter", "folder", "Convert its files"),
]


def text_targets(text, exclude=""):
    return _allowed(TEXT_TARGETS, exclude) if text.strip() else []


def folder_targets(folder, exclude=""):
    if not folder or not os.path.isdir(folder):
        return []
    out = _allowed(FOLDER_TARGETS, exclude)
    if not any(n.lower().endswith(PICTURES) for n in _names(folder)):
        out = [c for c in out if c[0] != "image_tools"]
    return out


def _names(folder):
    try:
        return [e.name for e in os.scandir(folder) if e.is_file()]
    except OSError:
        return []


def _files_in(folder):
    return sorted(os.path.join(folder, n) for n in _names(folder) if not n.startswith("."))


def offers(data, exclude=""):
    """[(route, action, button text, what to hand over)] for a send_out() dict."""
    data = data or {}
    out = []
    text = data.get("text") or ""
    out += [c + (text,) for c in text_targets(text, exclude)]
    files = [p for p in data.get("files") or () if p and os.path.isfile(p)]
    out += [c + (files,) for c in targets(files, exclude)]
    folder = data.get("folder") or ""
    taken = {c[0] for c in out}                     # one button per tool
    out += [c + (folder,) for c in folder_targets(folder, exclude) if c[0] not in taken]
    return out


def _give_text(screen, route, text):
    """Put text in the tool's box; what is already there is only replaced on a yes."""
    if route == "learn":                            # it asks before doing anything
        screen._ai_course(text)
        return
    box = {"text_editor": "_ed", "script_mode": "_input"}.get(route, "input")
    box = getattr(screen, box)

    def put():
        if route in ("text_workbench", "compressor"):
            screen.set_text(text)
        else:
            box.text = text
        if route == "text_editor":
            screen._file = None                     # new text: Save asks where
    there = getattr(screen, "source", None) or box.text
    if there.strip() and there != text:
        from screens.dialogs import confirm_popup
        confirm_popup("Replace the text?", "There is already text there.", put, "Replace")
    else:
        put()


def _give_folder(screen, route, folder):
    """Choose the folder in that tool, as its own button would. Nothing is started."""
    if route == "explorer":
        screen.go(folder)
    elif route == "disk_space":
        screen.path_in.text = folder
    elif route == "file_sorter":
        screen.use_folder(folder)
    elif route == "backup":
        screen.source, screen._plan = folder, None
        screen._save_cfg()
        screen._refresh_all()
    elif route == "sync":
        screen.a = folder
        screen._stale()
        screen._save_cfg()
        screen._refresh()
    elif route == "fast_transfer":
        screen._source = screen._src_lbl.text = folder
        screen._mark_stale()
    elif route == "gallery":
        if folder not in screen._sources:
            screen._sources.append(folder)
        screen._reload_files()
    elif route == "volumes":
        screen.add([folder])
    elif route == "image_tools":
        screen.add_paths(_files_in(folder))
    elif route == "converter":
        for p in _files_in(folder):
            screen.add_path(p)


def _hand_over(screen, action, paths, route=""):
    if action == "text":
        _give_text(screen, route, paths)
    elif action == "folder":
        _give_folder(screen, route, paths)
    elif action == "add":
        for p in paths:
            screen.add_path(p)
    elif action == "add_list":
        screen.add_paths(paths)
    elif action == "add_files":
        screen.add(paths)
    else:                                   # open_path, play, use, inspect
        getattr(screen, action)(paths[0])


def deliver(manager, route, action, paths):
    """Open the tool (building it first if needed), then give it the files."""
    app = App.get_running_app()
    if app is not None and hasattr(app, "_open_route"):
        app._open_route(route)
    else:
        manager.current = route
    tries = [0]

    def give(dt):
        tries[0] += 1
        if manager.has_screen(route) and manager.current == route:
            try:
                _hand_over(manager.get_screen(route), action, paths, route)
            except Exception as e:
                print(f"send to {route} failed: {e}")
        elif tries[0] < 50:                 # still "Loading..."
            Clock.schedule_once(give, 0.2)

    Clock.schedule_once(give, 0.2)


def _menu(manager, title, choices):
    """choices: offers()."""
    lay = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
    lay.add_widget(Label(text=title, font_size=sp(13), shorten=True, shorten_from="right",
                         size_hint_y=None, height=dp(30)))
    rows = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(6))
    rows.bind(minimum_height=rows.setter("height"))
    scroll = ScrollView(do_scroll_x=False)
    scroll.add_widget(rows)
    lay.add_widget(scroll)
    pop = Popup(title="Send to...", content=lay, size_hint=(0.9, None),
                height=min(dp(170 + 52 * len(choices)), Window.height * 0.92))
    for route, action, text, value in choices:
        b = Button(text=text, font_size=sp(14), size_hint_y=None, height=dp(46))
        b.bind(on_release=lambda w, r=route, a=action, v=value:
               (pop.dismiss(), deliver(manager, r, a, v)))
        rows.add_widget(b)
    cancel = Button(text="Cancel", font_size=sp(14), size_hint_y=None, height=dp(44))
    cancel.bind(on_release=lambda w: pop.dismiss())
    lay.add_widget(cancel)
    pop.open()
    return pop


def open_menu(manager, paths, exclude=""):
    options = targets(paths, exclude)
    if manager is None or not options:
        return None
    name = os.path.basename(paths[0]) + (f"  (+{len(paths) - 1} more)" if len(paths) > 1 else "")
    return _menu(manager, name, [c + (paths,) for c in options])


def offer(screen):
    """The "Send to" button of a screen with a send_out() method."""
    manager = screen.manager
    if manager is None:
        return None
    data = screen.send_out()
    choices = offers(data, screen.name)
    if not choices:
        pop = Popup(title="Send to...", size_hint=(0.85, None), height=dp(170),
                    content=Label(text="Nothing to send yet.", font_size=sp(14)))
        pop.open()
        return pop
    folder = data.get("folder") or ""
    title = os.path.basename(folder) or ("This text" if data.get("text") else "This file")
    return _menu(manager, title, choices)


def button(screen, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text="Send to", **kw)
    b.bind(on_release=lambda *a: offer(screen))
    return b


class SendButton(Button):
    """Hidden until there is something to send."""

    def __init__(self, screen, exclude="", **kw):
        kw.setdefault("font_size", sp(13))
        super().__init__(text="Send to...", size_hint_y=None, height=0, opacity=0,
                         disabled=True, **kw)
        self._screen, self._exclude, self.paths = screen, exclude, []
        self.bind(on_release=lambda *a: open_menu(self._screen.manager, self.paths, self._exclude))

    def set_files(self, paths):
        self.paths = [p for p in paths if p and os.path.isfile(p)]
        show = bool(self.paths)
        self.height = dp(42) if show else 0
        self.opacity = 1 if show else 0
        self.disabled = not show
        many = len(self.paths) > 1
        self.text = f"Send {len(self.paths)} files to..." if many else "Send to..."
