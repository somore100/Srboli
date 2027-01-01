# core/drop.py - drag files from the computer's file manager onto the window (desktop only).
# An open file picker goes to what was dropped; a tool that takes files gets them; anywhere
# else the "Send to..." list asks what to do with them.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.clock import Clock
from kivy.core.window import Window

from core import archive_core
from core import pathbar


def open_picker():
    """The file picker on screen right now, or None."""
    for ref in reversed(pathbar._ACTIVE):
        chooser = ref()
        if chooser is not None and chooser.get_root_window() is not None:
            return chooser
    return None


def into_picker(chooser, path):
    """Show the dropped folder, or the folder of the dropped file with it selected."""
    if os.path.isdir(path):
        chooser.path = path
        return
    chooser.path = os.path.dirname(path)
    Clock.schedule_once(lambda dt: setattr(chooser, "selection", [path]), 0.3)


def handle(manager, paths):
    """Returns what happened: "picker", "screen", "menu" or "nothing"."""
    from screens import send_to
    paths = [p for p in paths if os.path.exists(p)]
    if not paths:
        return "nothing"
    chooser = open_picker()
    if chooser is not None:
        into_picker(chooser, paths[0])
        return "picker"
    current = manager.current
    screen = manager.current_screen
    if current == "archive":                       # one archive opens; the rest gets packed
        if screen.mode == "open" and len(paths) == 1 and archive_core.is_archive_name(paths[0]):
            screen.open_path(paths[0])
        else:
            screen.add(paths)
        return "screen"
    if current == "volumes":                       # takes folders too
        screen.add(paths)
        return "screen"
    files = [p for p in paths if os.path.isfile(p)]
    if current == "converter":
        for folder in (p for p in paths if os.path.isdir(p)):
            files += sorted(e.path for e in os.scandir(folder) if e.is_file())
    if not files:
        return "nothing"
    if current == "drawing":                        # pictures go onto the page
        pictures = [p for p in files if p.lower().endswith(send_to.PICTURES)]
        if pictures:
            screen.add_pictures(pictures)
            return "screen"
    if current == "vault" and screen.vault is not None:     # an open vault takes them in
        screen.add_paths(files)
        return "screen"
    for route, action, _text in send_to.targets(files):
        if route == current:
            send_to._hand_over(screen, action, files)
            return "screen"
    return "menu" if send_to.open_menu(manager, files) else "nothing"


class Collector:
    """A drop of many files arrives one file at a time: wait until they stop."""

    def __init__(self, manager):
        self.manager, self.paths = manager, []
        self._go = Clock.create_trigger(self._run, 0.25)

    def dropped(self, window, filename, *a):
        path = os.fsdecode(filename)
        if path not in self.paths:
            self.paths.append(path)
        self._go.cancel()
        self._go()

    def _run(self, dt):
        paths, self.paths = self.paths, []
        try:
            handle(self.manager, paths)
        except Exception as e:
            print(f"drop failed: {e}")


def install(manager):
    collector = Collector(manager)
    Window.bind(on_drop_file=collector.dropped)
    return collector
