# screens/file_sorter_pick.py - "Choose files" after a File Rules preview: the matched
# files grouped by their folders. Tick a folder for everything in it, or single files.
# Unticked files are left where they are.
import os

from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.checkbox import CheckBox
from kivy.uix.image import AsyncImage
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView

from core import file_sorter_core as fs

ROWS_PER_FOLDER = 100       # more rows than this make a phone crawl
PICTURES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


def _text(text, size=12, cut="right", **kw):
    lbl = Label(text=text, font_size=sp(size), halign="left", valign="middle",
                shorten=True, shorten_from=cut, split_str="", **kw)
    lbl.bind(size=lbl.setter("text_size"))
    return lbl


def open_popup(plan, root, excluded, done):
    """`done(set of unticked paths)` is called when the popup's Done is pressed."""
    off = set(excluded)
    rules_of = dict(plan)
    tree = fs.folder_tree([p for p, _ in plan], root)
    opened = set()
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=2)
    box.bind(minimum_height=box.setter("height"))
    count = _text("", size_hint_y=None, height=dp(24))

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

    def draw(node, key, depth):
        for name in sorted(node["folders"], key=str.lower):
            child, sub = node["folders"][name], key + (name,)
            files = fs.tree_files(child)
            chosen = sum(p not in off for p in files)
            row = add_row(depth)
            row.add_widget(check(chosen == len(files),
                                 lambda on, files=files: set_files(files, on)))
            btn = Button(text=f"{'v' if sub in opened else '>'}  {name}   "
                              f"({chosen}/{len(files)})", font_size=sp(13))
            btn.bind(on_release=lambda w, k=sub: toggle(k))
            row.add_widget(btn)
            if sub in opened:
                draw(child, sub, depth + 1)
        files = sorted(node["files"], key=str.lower)
        for path in files[:ROWS_PER_FOLDER]:
            row = add_row(depth, 44)
            row.add_widget(check(path not in off,
                                 lambda on, path=path: set_files([path], on)))
            if os.path.splitext(path)[1].lower() in PICTURES:
                row.add_widget(AsyncImage(source=path, size_hint_x=None, width=dp(44)))
            rule = rules_of[path][0]
            extra = " + .txt" if fs.wants_sidecars(rules_of[path]) and fs.sidecars(path) else ""
            dest = rule["action"].get("dest")
            if dest:
                dest = fs.destination_folder(path, rule["action"], fs.keep_root(rule, path, root))
            where = f"-> {dest}" if dest else rule["action"]["type"]
            names = BoxLayout(orientation="vertical")
            names.add_widget(_text(os.path.basename(path) + extra, 12))
            # the end of the destination is the part that differs, so cut the start
            names.add_widget(_text(where, 10, cut="left", color=(0.7, 0.9, 0.7, 1)))
            row.add_widget(names)
        if len(files) > ROWS_PER_FOLDER:
            add_row(depth).add_widget(_text(
                f"... and {len(files) - ROWS_PER_FOLDER} more here (the folder's box "
                "covers them too)", 11))

    def redraw():
        box.clear_widgets()
        draw(tree, (), 0)
        count.text = f"{len(rules_of) - len(off)} of {len(rules_of)} files chosen"

    content = BoxLayout(orientation="vertical", spacing=6, padding=8)
    content.add_widget(count)
    sv = ScrollView(do_scroll_x=False, bar_width=dp(6), scroll_type=["bars", "content"])
    sv.add_widget(box)
    content.add_widget(sv)
    buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=6)
    all_btn, none_btn, done_btn = Button(text="All"), Button(text="None"), Button(text="Done")
    for b in (all_btn, none_btn, done_btn):
        buttons.add_widget(b)
    content.add_widget(buttons)
    popup = Popup(title="Choose files", content=content, size_hint=(0.96, 0.94))
    all_btn.bind(on_release=lambda *a: set_files(list(rules_of), True))
    none_btn.bind(on_release=lambda *a: set_files(list(rules_of), False))

    def finish(*a):
        popup.dismiss()
        done(off)

    done_btn.bind(on_release=finish)
    redraw()
    popup.parts = {"box": box, "count": count, "all": all_btn, "none": none_btn,
                   "done": done_btn, "toggle": toggle, "set": set_files}
    popup.open()
    return popup
