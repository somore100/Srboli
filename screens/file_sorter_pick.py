# screens/file_sorter_pick.py - the File Rules plan (what Preview found) and the result
# of Apply, each in a full-size window. In the plan the matched files are grouped by
# folder: tick a folder for everything in it, or single files. Unticked files stay.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import theme
from core import file_sorter_core as fs

ROWS_PER_FOLDER = 100       # more rows than this make a phone crawl
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIEWS = (("move", "Matched"), ("taken", "Name taken"), ("wait", "Not ready"),
         ("none", "No rule"))


def _text(text, size=12, cut="right", **kw):
    lbl = Label(text=text, font_size=sp(size), halign="left", valign="middle",
                shorten=True, shorten_from=cut, split_str="", **kw)
    lbl.bind(size=lbl.setter("text_size"))
    return lbl


def _scroller():
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=2)
    box.bind(minimum_height=box.setter("height"))
    sv = ScrollView(do_scroll_x=False, bar_width=dp(10), scroll_type=["bars", "content"],
                    scroll_wheel_distance=dp(60))
    sv.add_widget(box)
    return sv, box


def destination(path, rule, root):
    """(folder the rule puts this file in, or "" for rename / delete; True when a file of
    that name is already there)."""
    action = rule["action"]
    if not action.get("dest"):
        return "", False
    folder = fs.destination_folder(path, action, fs.keep_root(rule, path, root))
    return folder, os.path.exists(os.path.join(folder, os.path.basename(path)))


def open_log(summary, lines):
    """What Apply did, line by line."""
    content = BoxLayout(orientation="vertical", spacing=6, padding=8)
    head = _text(summary, 13, size_hint_y=None, height=dp(30))
    content.add_widget(head)
    sv, box = _scroller()
    for line in lines[-600:]:
        box.add_widget(_text(line, 10, cut="left", size_hint_y=None, height=dp(18)))
    content.add_widget(sv)
    close = Button(text="Close", size_hint_y=None, height=dp(44))
    content.add_widget(close)
    popup = Popup(title="Done", content=content, size_hint=(0.97, 0.95))
    close.bind(on_release=lambda *a: popup.dismiss())
    popup.parts = {"head": head, "box": box, "close": close}
    popup.open()
    return popup


def open_popup(plan, root, excluded, done, scanned=(), incomplete=None, apply=None):
    """`done(set of unticked paths)` is called on Close and before `apply()`."""
    off = set(excluded)
    incomplete = incomplete or {}
    rules_of = dict(plan)
    where = {p: destination(p, rules[0], root) for p, rules in plan}
    matched = set(rules_of)
    extras = {f[0] for p, rules in plan if fs.wants_sidecars(rules) for f in fs.sidecars(p)}
    shown = {"move": [p for p, _ in plan],
             "taken": [p for p, _ in plan if where[p][1]],
             "wait": [p for p, _ in plan if p in incomplete],
             "none": [p for p in scanned if p not in matched and p not in extras]}
    view = {"key": "move"}
    opened = set()
    sv, box = _scroller()
    count = _text("", 13, size_hint_y=None, height=dp(30))

    def check(active, on_change):
        cb = CheckBox(active=active, size_hint=(None, 1), width=dp(34))
        cb.bind(active=lambda w, v: on_change(v))
        return cb

    def set_files(paths, on):
        if on:
            off.difference_update(paths)
        else:
            off.update(paths)
        redraw()

    def toggle(key):
        opened.symmetric_difference_update({key})
        redraw()

    def add_row(depth, height=36):
        row = BoxLayout(size_hint_y=None, height=dp(height), spacing=4,
                        padding=(dp(14) * min(depth, 6), 0, 0, 0))
        box.add_widget(row)
        return row

    def file_row(path, depth):
        matched_rule = path in rules_of
        row = add_row(depth, 58 if matched_rule else 40)
        if matched_rule:
            row.add_widget(check(path not in off,
                                 lambda on, path=path: set_files([path], on)))
        if os.path.splitext(path)[1].lower() in PICTURES:
            row.add_widget(AsyncImage(source=path, size_hint_x=None, width=dp(50)))
        names = BoxLayout(orientation="vertical")
        row.add_widget(names)
        if not matched_rule:
            names.add_widget(_text(os.path.basename(path), 12))
            return
        rule = rules_of[path][0]
        extra = " + .txt" if fs.wants_sidecars(rules_of[path]) and fs.sidecars(path) else ""
        names.add_widget(_text(os.path.basename(path) + extra, 12))
        folder, taken = where[path]
        verb = rule["action"]["type"]
        # the end of the destination is the part that differs, so cut the start
        names.add_widget(_text(f"{verb} -> {folder}" if folder else verb, 11, cut="left",
                               color=(0.7, 0.9, 0.7, 1)))
        note = f"rule: {rule.get('name', '?')}"
        if path in incomplete:
            note = f"not ready: {incomplete[path]}"
        elif taken:
            note = "a file with this name is there: a number is added"
        names.add_widget(_text(note, 10, color=(0.95, 0.75, 0.4, 1)
                               if path in incomplete or taken else (0.6, 0.6, 0.6, 1)))

    def draw(node, key, depth):
        for name in sorted(node["folders"], key=str.lower):
            child, below = node["folders"][name], key + (name,)
            files = fs.tree_files(child)
            chosen = sum(p not in off for p in files)
            row = add_row(depth)
            if view["key"] != "none":
                row.add_widget(check(chosen == len(files),
                                     lambda on, files=files: set_files(files, on)))
                label = f"({chosen}/{len(files)})"
            else:
                label = f"({len(files)})"
            btn = Button(text=f"{'v' if below in opened else '>'}  {name}   {label}",
                         font_size=sp(13))
            btn.bind(on_release=lambda w, k=below: toggle(k))
            row.add_widget(btn)
            if below in opened:
                draw(child, below, depth + 1)
        files = sorted(node["files"], key=str.lower)
        for path in files[:ROWS_PER_FOLDER]:
            file_row(path, depth)
        if len(files) > ROWS_PER_FOLDER:
            add_row(depth).add_widget(_text(
                f"... and {len(files) - ROWS_PER_FOLDER} more here (the folder's box "
                "covers them too)", 11))

    def redraw():
        box.clear_widgets()
        draw(fs.folder_tree(shown[view["key"]], root), (), 0)
        chosen = len(rules_of) - len(off)
        count.text = f"{chosen} of {len(rules_of)} files will be handled"
        if apply_btn:
            apply_btn.text = f"Apply to {chosen}"
            apply_btn.disabled = chosen == 0
        for key, button in tabs.items():
            button.background_color = (0.3, 0.6, 1, 1) if key == view["key"] else theme.button_colour()

    def show(key):
        view["key"] = key
        redraw()
        sv.scroll_y = 1

    content = BoxLayout(orientation="vertical", spacing=6, padding=8)
    content.add_widget(count)
    tab_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=4)
    tabs = {}
    for key, title in VIEWS:
        tabs[key] = Button(text=f"{title}\n{len(shown[key])}", font_size=sp(11),
                           halign="center", line_height=0.9)
        tabs[key].bind(on_release=lambda w, k=key: show(k))
        tab_row.add_widget(tabs[key])
    content.add_widget(tab_row)
    content.add_widget(sv)
    buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=6)
    all_btn, none_btn, done_btn = Button(text="All"), Button(text="None"), Button(text="Close")
    apply_btn = Button(text="Apply") if apply else None
    for b in (all_btn, none_btn, done_btn, apply_btn):
        if b:
            buttons.add_widget(b)
    content.add_widget(buttons)
    popup = Popup(title="Plan: nothing has been changed yet", content=content,
                  size_hint=(0.97, 0.95), auto_dismiss=False)
    all_btn.bind(on_release=lambda *a: set_files(list(rules_of), True))
    none_btn.bind(on_release=lambda *a: set_files(list(rules_of), False))

    def finish(*a):
        popup.dismiss()
        done(off)

    done_btn.bind(on_release=finish)
    if apply_btn:
        apply_btn.bind(on_release=lambda *a: (finish(), apply()))
    redraw()
    popup.parts = {"box": box, "scroll": sv, "count": count, "all": all_btn,
                   "none": none_btn, "done": done_btn, "apply": apply_btn, "tabs": tabs,
                   "toggle": toggle, "set": set_files}
    popup.open()
    return popup
