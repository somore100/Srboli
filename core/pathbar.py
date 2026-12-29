# core/pathbar.py
# Adds a "type / paste a path" bar + quick-jump buttons to EVERY
# FileChooserIconView in the app, without touching the ~30 call sites.
#
# install() swaps `kivy.uix.filechooser.FileChooserIconView` for a subclass
# BEFORE any screen module does `from kivy.uix.filechooser import
# FileChooserIconView`. When the chooser is put into a vertical BoxLayout
# (every picker in the app does this), the subclass inserts the bar above
# itself. Callers still use .path / .selection / on_submit exactly as before.
#
# The bar also shows WHY a list is empty ("Can't read this folder" vs
# "Empty folder"), which a bare FileChooser never says.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import threading
import weakref
from time import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.widget import Widget
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from core import locations
from core.android_storage import shared_storage_root

_installed = False
PREVIEW_ON = lambda: True        # main.py swaps in the Settings switch
THUMBS_ON = lambda: True         # likewise: pictures instead of type icons
LIST_ICONS = lambda: True        # likewise: an icon beside each name in the list view
SORT = ["name"]                  # remembered for the session: name, date, size, type
SORTS = [("name", "Name"), ("date", "Date, newest first"), ("size", "Size, largest first"),
         ("type", "Type")]
VIEW = [None]                    # None: each picker keeps its own; else "icon" or "list"
TREE_LIMIT = 300                 # Kivy's tree list builds every line: fine up to this many
MAX_ROWS = 15000                 # the recycled views show at most this many of a folder
_ACTIVE = []                     # pickers on screen, newest last (for Ctrl+F)
_THUMBS = []                     # one thumbnail maker for the whole app
_ICON_TEX = {}
_TREE_MODE = [False]      # remembered for the session: history vs folder levels


def _is_android():
    from core.android_storage import ON_ANDROID
    return ON_ANDROID


def allowed_roots():
    """Folders the picker may stay inside. On Android, "/", "/storage" and
    "/storage/emulated" can't be listed by apps (EACCES): walking up into them
    left the picker on a stale, empty list. Elsewhere: no restriction."""
    if not _is_android():
        return None
    from core.android_storage import shared_storage_root, removable_volumes
    roots = [os.path.abspath(shared_storage_root())]
    roots += [os.path.abspath(p) for _, p in removable_volumes()]
    return roots


def inside_allowed(path, roots):
    if roots is None:
        return True
    p = os.path.abspath(path)
    return any(p == r or p.startswith(r.rstrip(os.sep) + os.sep)
               for r in roots)


def _fs_root(path):
    """'/' on Linux/mac/Android, the drive root (C:\\) on Windows."""
    if os.name == "nt":
        drive = os.path.splitdrive(os.path.abspath(path or "."))[0]
        return (drive or "C:") + "\\"
    return "/"


def _clean(text):
    t = (text or "").strip().strip("\"'")
    if not t:
        return ""
    local = locations.resolve(t)            # mtp://, smb://... from the file manager
    if local is None:
        return t
    t = local
    return os.path.abspath(os.path.expandvars(os.path.expanduser(t)))


def folder_state(path):
    """('ok'|'empty'|'denied'|'missing', None) without listing the folder."""
    if not os.path.isdir(path):
        return "missing"
    if not os.access(path, os.R_OK | os.X_OK):
        return "denied"
    try:
        with os.scandir(path) as it:
            for _ in it:
                return "ok"
        return "empty"
    except PermissionError:
        return "denied"
    except OSError:
        return "denied"


CHUNK = 200             # files looked at between two updates of a big folder


NARROW_BAR = 600        # dp: under this (a phone) the less used buttons go into "More"
QUIET = (0.19, 0.20, 0.24, 1)            # a shortcut: somewhere to go, not something to do
# (solid colours: a see-through button shows seams where its rounded picture overlaps)
HERE = (0.20, 0.36, 0.56, 1)             # the shortcut or path step you are in
ACTION = (0.24, 0.27, 0.33, 1)
MUTED, WARN = (0.72, 0.74, 0.8, 1), (1, 0.6, 0.4, 1)
WIDE_BAR = 900          # dp: from here the shortcuts and view buttons share one row
BIG_TILES = 1100        # dp: from here the picture view draws bigger tiles (not on a phone)


def _text_width(text, size):
    from kivy.core.text import Label as CoreLabel
    label = CoreLabel(text=text, font_size=size)
    label.refresh()
    return label.texture.size[0]


def crumbs_for(path, home, roots=None):
    """[(name, folder)] from the top down to `path`, for the clickable path."""
    path = os.path.abspath(path)
    steps = []
    while True:
        if home and os.path.normcase(path) == os.path.normcase(home):
            steps.append(("Home" if not _is_android() else "Phone", path))
            break
        parent = os.path.dirname(path)
        if parent == path:                              # the top: "/" or "C:\\"
            steps.append((path.rstrip("\\") or "/", path))
            break
        steps.append((os.path.basename(path), path))
        path = parent
    steps.reverse()
    if roots is not None:                               # only where an app may go
        steps = [(n, p) for n, p in steps if inside_allowed(p, roots)]
    return steps


class Crumbs(ScrollView):
    """The path as steps you can click; long ones scroll, showing the end."""

    def __init__(self, go, **kw):
        super().__init__(do_scroll_y=False, bar_width=0, **kw)
        self._go = go
        self._row = BoxLayout(size_hint=(None, 1), spacing=dp(2))
        self._row.bind(minimum_width=self._row.setter("width"))
        self.add_widget(self._row)
        self._row.bind(width=self._to_end)
        self.bind(width=self._to_end)

    def _to_end(self, *a):
        self.scroll_x = 1 if self._row.width > self.width else 0

    def show(self, steps):
        self._row.clear_widgets()
        for i, (name, folder) in enumerate(steps):
            if i:
                self._row.add_widget(Label(text="/", size_hint_x=None, width=dp(10),
                                           font_size=sp(12), color=MUTED))
            short = name if len(name) <= 28 else name[:18] + "..." + name[-7:]
            b = Button(text=short, font_size=sp(13), size_hint_x=None,
                       width=max(dp(34), _text_width(short, sp(13)) + dp(22)),
                       background_color=HERE if i == len(steps) - 1 else QUIET)
            b.bind(on_release=lambda w, f=folder: self._go(f))
            self._row.add_widget(b)
        self._to_end()


def tile_scale(width):
    """How much bigger than usual the tiles are in a list this wide."""
    return 1.3 if width >= dp(BIG_TILES) and not _is_android() else 1.0


class PathBar(BoxLayout):
    def __init__(self, chooser, **kw):
        super().__init__(orientation="vertical", size_hint_y=None, spacing=dp(4),
                         height=dp(40) + dp(34) + dp(34) + dp(18) + dp(12), **kw)
        self._chooser = chooser

        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self._input = TextInput(
            multiline=False, write_tab=False, font_size=sp(13),
            hint_text="Type or paste a folder path",
            foreground_color=(1, 1, 1, 1), hint_text_color=(0.6, 0.6, 0.6, 1),
            background_color=(0.12, 0.12, 0.12, 1),
            cursor_color=(0.4, 0.75, 1, 1), padding=(dp(8), dp(10)))
        self._input.bind(on_text_validate=lambda *a: self._go())
        self._input.bind(focus=self._focused)
        go = self._go_btn = Button(text="Edit", size_hint_x=None, width=dp(56), font_size=sp(13),
                                   background_color=ACTION)
        go.bind(on_release=lambda *a: self._go_pressed(), on_touch_down=self._keep_focus)
        self._editing = False
        self._crumbs = Crumbs(self._open)
        self._slot = BoxLayout()
        self._slot.add_widget(self._crumbs)
        self._error = False
        self._paste_btn = Button(text="Paste", font_size=sp(12),
                                 background_color=ACTION)
        self._paste_btn.bind(on_release=lambda *a: self._paste())
        self._hist, self._hpos, self._navigating = [], -1, False
        self._tree = _TREE_MODE[0]       # False: history, True: folder levels
        self._down = []                  # folders we climbed out of (for ">")
        self._tree_move = False
        self._roots = allowed_roots()
        self._last_ok = chooser.path
        self._reverting = False
        self._back = Button(text="<", size_hint_x=None, width=dp(38),
                            font_size=sp(14))
        self._fwd = Button(text=">", size_hint_x=None, width=dp(38),
                           font_size=sp(14))
        self._mode_btn = Button(text="", size_hint_x=None, width=dp(52),
                                font_size=sp(12),
                                background_color=ACTION)
        self._back.bind(on_release=lambda *a: self._nav(-1))
        self._fwd.bind(on_release=lambda *a: self._nav(1))
        self._mode_btn.bind(on_release=lambda *a: self._toggle_mode())
        for w in (self._back, self._fwd, self._mode_btn, self._slot, go):
            row.add_widget(w)
        self._row = row
        self.add_widget(row)

        self._chips = BoxLayout(size_hint_y=None, height=dp(34),
                                spacing=dp(4))
        self.add_widget(self._chips)

        # how the folder is shown and in what order, and the search (Ctrl+F)
        ctl = BoxLayout(size_hint_y=None, height=dp(34), spacing=dp(4))
        self._view_btn = Button(text="", font_size=sp(12), background_color=ACTION)
        self._sort_btn = Button(text="", font_size=sp(12), background_color=ACTION)
        self._find_btn = Button(text="Search (Ctrl+F)", font_size=sp(12), background_color=ACTION)
        self._more_btn = Button(text="More", font_size=sp(12), size_hint_x=None, width=dp(62),
                                background_color=ACTION)
        self._view_btn.bind(on_release=lambda *a: self._flip_view())
        self._sort_btn.bind(on_release=lambda *a: self._next_sort())
        self._find_btn.bind(on_release=lambda *a: chooser.toggle_search())
        self._more_btn.bind(on_release=lambda *a: self._more())
        self._ctl, self._spacer, self._shape = ctl, Widget(), None
        self._shortcuts = []
        self._refresh_ctl()

        # the folder you are in and how much is in it, or why it can't be shown
        self._status = Label(text="", font_size=sp(12), size_hint_y=None,
                             height=dp(20), halign="left", valign="middle", color=MUTED,
                             shorten=True, shorten_from="right", padding=(dp(4), 0))
        self._status.bind(size=lambda i, s: setattr(i, "text_size", s))
        self.add_widget(self._status)

        self._build_chips()
        self._arrange("mid")
        chooser.bind(path=self._sync, files=lambda *a: self._heading())
        self.bind(width=lambda w, v: self._arrange(
            "wide" if v >= dp(WIDE_BAR) else "narrow" if v < dp(NARROW_BAR) else "mid"))
        self._sync()

    def _arrange(self, shape):
        """One row of buttons on a wide window, two in between, and on a phone one short
        row with the rest under "More"."""
        if shape == self._shape:
            return
        self._shape = shape
        for box in (self._chips, self._ctl):
            box.clear_widgets()
        acts = (self._view_btn, self._sort_btn, self._find_btn)
        for w in self._shortcuts:
            w.size_hint_x, w.width = (None, dp(100)) if shape == "wide" else (1, w.width)
        for w in self._shortcuts[:3] if shape == "narrow" else self._shortcuts:
            self._chips.add_widget(w)
        for w, width in zip(acts, (150, 210, 140)):
            w.size_hint_x, w.width = (None, dp(width)) if shape == "wide" else (1, w.width)
        if shape == "narrow":
            self._chips.add_widget(self._more_btn)
        else:
            self._paste_btn.size_hint_x = None if shape == "wide" else 1
            self._paste_btn.width = dp(80)
            self._chips.add_widget(self._paste_btn)
        if shape == "wide":
            for w in (self._spacer,) + acts:
                self._chips.add_widget(w)
        elif shape == "mid":
            for w in acts:
                self._ctl.add_widget(w)
        if shape == "mid" and self._ctl.parent is None:
            self.add_widget(self._ctl, index=1)          # above the heading
        elif shape != "mid" and self._ctl.parent is not None:
            self.remove_widget(self._ctl)
        if shape == "narrow" and self._mode_btn.parent is not None:
            self._row.remove_widget(self._mode_btn)
        elif shape != "narrow" and self._mode_btn.parent is None:
            self._row.add_widget(self._mode_btn, index=2)   # after "<" ">"
        self.height = dp(40) + dp(34) + dp(20) + dp(8) + (dp(38) if shape == "mid" else 0)

    def _more(self):
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        pop = Popup(title="More", content=box, size_hint=(None, None), size=(dp(280), dp(330)))
        for text, fn in ((self._view_btn.text, self._flip_view), (self._sort_btn.text, self._next_sort),
                         ("Search", self._chooser.toggle_search), ("Paste a path", self._paste),
                         ("Arrows: " + ("folder levels" if self._tree else "history"),
                          self._toggle_mode)):
            b = Button(text=text, font_size=sp(14))
            b.bind(on_release=lambda w, f=fn: (pop.dismiss(), f()))
            box.add_widget(b)
        pop.open()
        return pop

    # typing a path -----------------------------------------------------
    def _edit(self, on):
        if on == self._editing:
            return
        self._editing = on
        self._slot.clear_widgets()
        self._slot.add_widget(self._input if on else self._crumbs)
        self._go_btn.text = "Go" if on else "Edit"
        if on:
            self._input.text = self._chooser.path
            Clock.schedule_once(lambda dt: (setattr(self._input, "focus", True),
                                            self._input.select_all()), 0.1)
        else:
            self._input.focus = False

    def _go_pressed(self):
        if not self._editing:
            self._edit(True)
            return
        self._go()
        self._edit(False)

    def _keep_focus(self, button, touch):
        if button.collide_point(*touch.pos):            # "Go" must not count as clicking away
            from kivy.uix.behaviors import FocusBehavior
            FocusBehavior.ignored_touch.append(touch)

    def _focused(self, box, focus):
        if not focus and self._editing:                 # clicked elsewhere, or Enter
            Clock.schedule_once(lambda dt: None if self._input.focus else self._edit(False), 0.1)

    # the heading -------------------------------------------------------
    def _say(self, text):
        self._error = True
        self._status.color = WARN
        self._status.text = text

    def _heading(self):
        if self._error:
            return
        path = os.path.abspath(self._chooser.path)
        name = os.path.basename(path.rstrip("/\\")) or path
        if path == os.path.abspath(shared_storage_root()):      # not "0" on a phone
            name = "Phone" if _is_android() else "Home"
        count = len(self._chooser.files)
        self._status.color = MUTED
        self._status.text = name + (f"  -  {count} item" + ("" if count == 1 else "s") if count else "")

    # chips -------------------------------------------------------------
    def _build_chips(self):
        home = shared_storage_root()
        from core.android_storage import ON_ANDROID, removable_volumes
        if ON_ANDROID:
            # Android refuses to list "/" and "/storage" to apps, so those
            # shortcuts only ever showed "no permission". Offer the phone's
            # shared storage plus any SD card / USB drive instead.
            targets = [("Phone", home)] + removable_volumes()
        else:
            targets = [("Home", home), ("Root", _fs_root(home))]
        for name in ("DCIM", "Download", "Pictures", "Movies", "Music"):
            p = os.path.join(home, name)
            if os.path.isdir(p):
                targets.append((name, p))
        targets = targets[:5]
        phones = [] if ON_ANDROID else locations.devices()
        if phones:                          # they come first: that is why one is plugged in
            targets = targets[:2] + phones[:2] + targets[2:]
        for label, p in targets:
            b = Button(text=label, font_size=sp(12), shorten=True,
                       background_color=QUIET)
            b.folder = os.path.abspath(p)
            b.bind(on_release=lambda inst, pp=p: self._open(pp))
            self._shortcuts.append(b)

    # behaviour ---------------------------------------------------------
    def _refresh_ctl(self):
        self._view_btn.text = "View: " + self._chooser.view_text()
        self._sort_btn.text = "Sort: " + dict(SORTS)[SORT[0]]

    def _flip_view(self):
        new = "list" if self._chooser._mode == "icon" else "icon"
        VIEW[0] = new
        self._chooser.set_view(new)
        self._refresh_ctl()

    def _next_sort(self):
        names = [k for k, _ in SORTS]
        SORT[0] = names[(names.index(SORT[0]) + 1) % len(names)]
        self._chooser._trigger_update()
        self._refresh_ctl()

    def _open(self, path):
        self._edit(False)
        self._input.text = path
        self._go()

    def _paste(self):
        try:
            from kivy.core.clipboard import Clipboard
            txt = Clipboard.paste()
        except Exception:
            txt = ""
        if txt:
            self._input.text = txt.strip().splitlines()[0]
            self._go()
        else:
            self._say("Clipboard is empty")

    def _go(self):
        p = _clean(self._input.text)
        if not p:
            return
        if locations.ADDRESS.match(p):
            self._say(locations.why_not(p))
            return
        if os.path.isfile(p):
            folder = os.path.dirname(p)
            self._chooser.path = folder
            Clock.schedule_once(
                lambda dt: setattr(self._chooser, "selection", [p]), 0.2)
            return
        state = folder_state(p)
        if state == "missing":
            self._say("Not found: " + p)
            return
        if state == "denied":
            self._say("No permission to read this folder"
                      " (Android: allow 'all files access')")
            return
        self._chooser.path = p

    def _parent(self):
        p = os.path.abspath(self._chooser.path)
        parent = os.path.dirname(p.rstrip("/\\")) or _fs_root(p)
        if (parent and parent != p and os.path.isdir(parent)
                and inside_allowed(parent, self._roots)):
            return parent
        return None

    def _up(self):
        parent = self._parent()
        if parent:
            self._down.append(os.path.abspath(self._chooser.path))
            self._tree_move = True
            try:
                self._chooser.path = parent
            finally:
                self._tree_move = False

    def _down_into(self):
        cur = os.path.abspath(self._chooser.path)
        while self._down:
            child = self._down.pop()
            if os.path.dirname(child.rstrip("/\\")) == cur \
                    and os.path.isdir(child):
                self._tree_move = True
                try:
                    self._chooser.path = child
                finally:
                    self._tree_move = False
                return

    def _toggle_mode(self):
        self._tree = not self._tree
        _TREE_MODE[0] = self._tree
        self._update_nav()

    def _nav(self, step):
        if self._tree:
            self._up() if step < 0 else self._down_into()
        else:
            self._hist_go(step)

    def _hist_go(self, step):
        i = self._hpos + step
        if 0 <= i < len(self._hist):
            self._hpos = i
            self._navigating = True
            self._chooser.path = self._hist[i]
            self._navigating = False
            self._update_nav()

    def _update_nav(self):
        self._mode_btn.text = "Tree" if self._tree else "Hist"
        if self._tree:
            # "<" = up one folder level, ">" = back down into the folder you
            # just climbed out of
            self._back.disabled = self._parent() is None
            cur = os.path.abspath(self._chooser.path)
            self._fwd.disabled = not any(
                os.path.dirname(c.rstrip("/\\")) == cur for c in self._down)
        else:
            self._back.disabled = self._hpos <= 0
            self._fwd.disabled = self._hpos >= len(self._hist) - 1

    def _sync(self, *a):
        p = self._chooser.path
        if self._reverting:
            return
        # Never leave the folders an app is allowed to read, and never stay
        # on a folder we can't open: go back to the last good one and say why.
        bad = None
        if not inside_allowed(p, self._roots):
            bad = "That's the top of the storage an app can browse."
        elif folder_state(p) == "denied":
            bad = "Android doesn't let apps open that folder."
        if bad and self._last_ok and p != self._last_ok:
            self._reverting = True
            try:
                self._chooser.path = self._last_ok
            finally:
                self._reverting = False
            self._input.text = self._last_ok
            self._say(bad)
            self._update_nav()
            return
        self._last_ok = p
        if not self._tree_move and self._down:
            cur = os.path.abspath(p)
            # moved somewhere unrelated: the "go back down" trail is stale
            if not any(os.path.dirname(c.rstrip("/\\")) == cur
                       or c.startswith(cur.rstrip(os.sep) + os.sep)
                       for c in self._down):
                self._down = []
        if not self._navigating and (not self._hist
                                     or self._hist[self._hpos] != p):
            del self._hist[self._hpos + 1:]      # new branch drops "forward"
            self._hist.append(p)
            self._hpos = len(self._hist) - 1
        self._update_nav()
        if not self._input.focus:
            self._input.text = p
        state = folder_state(p)
        empty = "Empty folder"
        if state == "empty" and _is_android():
            try:
                from core.android_storage import has_full_storage_access
                if not has_full_storage_access():
                    # Android shows folders like Music as empty without it
                    empty = ("Looks empty - Android hides other apps' files "
                             "until Srboli gets \"all files access\" "
                             "(Settings > Apps > Srboli > Permissions).")
            except Exception:
                pass
        self._crumbs.show(crumbs_for(p, shared_storage_root(), self._roots))
        for b in self._shortcuts:
            b.background_color = HERE if b.folder == os.path.abspath(p) else QUIET
        self._error = False
        if state == "ok":
            self._heading()
        else:
            self._say({"empty": empty, "denied": "Can't read this folder (no permission?)",
                       "missing": "Folder not found"}.get(state, ""))


class PreviewBar(BoxLayout):
    """Under a file picker: a thumbnail or the first lines of the highlighted
    file, so files can be told apart by what is in them, not only by name.
    Takes no room until something is highlighted."""

    def __init__(self, chooser, **kw):
        super().__init__(size_hint_y=None, height=0, spacing=dp(6), **kw)
        self._chooser = chooser
        self._picture = None
        self._token = 0
        self._shown = None
        from kivy.uix.image import Image
        self._img = Image(size_hint_x=None, width=0, fit_mode="contain")
        self._lab = Label(text="", font_size=sp(11), halign="left", valign="top",
                          markup=True)
        self._lab.bind(size=lambda i, s: setattr(i, "text_size", s))
        self.add_widget(self._img)
        self.add_widget(self._lab)
        chooser.bind(selection=lambda *a: self._update())

    def _update(self):
        sel = self._chooser.selection
        if not PREVIEW_ON() or not sel or locations.is_remote(sel[-1]):
            self._shown = None
            self.height = 0
            return
        path = sel[-1]
        if path == self._shown:
            return
        self._shown = path
        from core import preview_core
        d = preview_core.describe(path)
        more = f"  (+{len(sel) - 1} more selected)" if len(sel) > 1 else ""
        head = "[b]" + d["name"].replace("[", "(").replace("]", ")") + "[/b]" + more
        body = d["text"].replace("[", "(").replace("]", ")")
        self._lab.text = head + "\n" + d["info"] + ("\n" + body if body else "")
        self.height = dp(110)
        self._img.width = 0
        self._token += 1
        if d["kind"] == "image":
            token = self._token

            def work():
                png = preview_core.thumbnail_png(path, 220)
                Clock.schedule_once(lambda dt: self._set_picture(token, png))
            import threading
            threading.Thread(target=work, daemon=True).start()

    def _set_picture(self, token, png):
        if token != self._token or not png:
            return
        import io

        from kivy.core.image import Image as CoreImage
        try:
            self._img.texture = CoreImage(io.BytesIO(png), ext="png").texture
            self._img.width = dp(104)
        except Exception:
            pass


# ── the picture view: a tile per file ────────────────────────────────────────
def _thumbs():
    if not _THUMBS:
        from core import file_icons
        _THUMBS.append(file_icons.Thumbs())
    return _THUMBS[0]


def _texture(png):
    import io

    from kivy.core.image import Image as CoreImage
    return CoreImage(io.BytesIO(png), ext="png").texture


def _icon_texture(kind):
    if kind not in _ICON_TEX:
        from core import file_icons
        _ICON_TEX[kind] = _texture(file_icons.icon_png(kind, 128))
    return _ICON_TEX[kind]


def _wants_thumb(ctrl, path, kind):
    """A small picture of this file instead of its type icon?"""
    from core import file_icons
    return (ctrl is not None and THUMBS_ON() and not locations.is_remote(path)
            and file_icons.can_thumb(kind))


def _list_thumb(ctrl, icon, path, kind):
    def arrived(png):
        def put(dt):
            try:
                icon.texture = _texture(png)
            except Exception:
                pass
        Clock.schedule_once(put)

    gen = ctrl._gen
    _thumbs().request(path, kind, 160, arrived, lambda: ctrl._gen == gen)


def _add_icon(node, ctrl=None):
    """A type icon in front of the name of a line in the tree list (Kivy's FileListEntry:
    a box holding the name and the size). Tiles and big folders draw their own."""
    if not LIST_ICONS() or getattr(node, "_icon_added", False) or not hasattr(node, "is_leaf"):
        return
    try:
        from kivy.uix.image import Image
        from core import file_icons
        box = node.children[0]
        name = os.path.basename(node.path.rstrip("/\\"))
        kind = file_icons.category(name or "..", os.path.isdir(node.path))
        icon = Image(texture=_icon_texture(kind), size_hint_x=None, width=dp(28),
                     fit_mode="contain")
        box.add_widget(icon, index=len(box.children))
        node._icon_added = True
        if not os.path.isdir(node.path) and _wants_thumb(ctrl, node.path, kind):
            icon.width = dp(44)
            _list_thumb(ctrl, icon, node.path, kind)
    except Exception as e:                  # a different Kivy layout: names only
        print(f"list icon skipped: {e}")


class IconEntry(Widget):
    """One tile of the picture view: a type icon (or a thumbnail of the picture or video),
    the name and the size. Light on purpose, and reusable: fill() points it at another
    file, so a folder of tens of thousands of files only ever builds the few tiles on screen.
    Answers to the same things Kivy's own entry does (path, selected, locked)."""
    path = StringProperty("")
    selected = BooleanProperty(False)
    locked = BooleanProperty(False)
    hovered = BooleanProperty(False)          # the mouse is over it (computers only)

    def __init__(self, ctx=None, **kw):
        super().__init__(size_hint=(None, None), size=(dp(104), dp(118)), **kw)
        from kivy.uix.image import Image
        self._ctrl = lambda: None
        self._token = 0
        self.kind = "other"
        with self.canvas.before:
            self._color = Color(0.3, 0.55, 0.95, 0)
            self._rect = RoundedRectangle(radius=[dp(8)])
        self._img = Image(size_hint=(None, None), size=(dp(72), dp(72)), fit_mode="contain")
        self._name = Label(text="", font_size=sp(11), halign="center", valign="middle",
                           shorten=True, shorten_from="center")
        self._size = Label(text="", font_size=sp(10), color=(0.75, 0.75, 0.75, 1))
        for w in (self._img, self._name, self._size):
            self.add_widget(w)
        self.bind(pos=self._place, size=self._place, selected=self._mark, hovered=self._mark)
        self._place()
        if ctx:
            self.fill(ctx)

    def fill(self, ctx):
        from core import file_icons
        self._ctrl = ctx["controller"]
        self.path = ctx["path"]
        self.hovered = False
        name, isdir = ctx["name"], ctx["isdir"]
        up = name.rstrip("/\\") == ".."
        self.kind = file_icons.category(name, isdir)
        self._name.text = ".." if up else name       # not "Up": a folder can be called that
        try:
            self._size.text = "" if isdir else str(ctx["get_nice_size"]())
        except Exception:
            self._size.text = ""
        self._img.texture = _icon_texture(self.kind)
        ctrl = self._ctrl()
        self.selected = bool(ctrl is not None and self.path in ctrl.selection)
        self._mark()
        self._token += 1
        token = self._token
        if not isdir and not up and _wants_thumb(ctrl, self.path, self.kind):
            gen = ctrl._gen
            _thumbs().request(self.path, self.kind, 160, lambda png: self._arrived(png, token),
                              lambda: self._token == token and ctrl._gen == gen)

    def _arrived(self, png, token):
        Clock.schedule_once(lambda dt: self._set_thumb(png, token))

    def _set_thumb(self, png, token):
        if token != self._token:                 # this tile has been given another file since
            return
        try:
            self._img.texture = _texture(png)
        except Exception:
            pass

    def _place(self, *a):
        k = max(1.0, self.width / dp(104))         # a bigger tile: everything in it grows
        self._rect.pos, self._rect.size = self.pos, self.size
        self._img.size = (dp(72) * k, dp(72) * k)
        self._img.pos = (self.x + (self.width - self._img.width) / 2, self.y + dp(40) * k)
        self._name.font_size, self._size.font_size = sp(11) * k, sp(10) * k
        self._name.pos, self._name.size = (self.x + dp(2), self.y + dp(21) * k), (self.width - dp(4), dp(16) * k)
        self._name.text_size = self._name.size
        self._size.pos, self._size.size = (self.x, self.y + dp(5) * k), (self.width, dp(14) * k)

    def _mark(self, *a):
        self._color.a = 0.45 if self.selected else 0.18 if self.hovered else 0

    def on_touch_down(self, touch):
        ctrl = self._ctrl()
        if ctrl is not None and self.collide_point(*touch.pos):
            return ctrl.entry_touched(self, touch)
        return False

    def on_touch_up(self, touch):
        ctrl = self._ctrl()
        if ctrl is not None and self.collide_point(*touch.pos):
            return ctrl.entry_released(self, touch)
        return False


class RowEntry(IconEntry):
    """One line of the list view for a big folder: icon, name, size."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = (1, None)
        self.size = (dp(100), dp(44))
        self._img.size = (dp(38), dp(38))
        self._name.halign = "left"
        self._name.shorten_from = "right"
        self._size.halign = "right"

    def _place(self, *a):
        self._rect.pos, self._rect.size = self.pos, self.size
        self._img.pos = (self.x + dp(6), self.y + (self.height - self._img.height) / 2)
        self._size.pos, self._size.size = (self.right - dp(96), self.y), (dp(90), self.height)
        self._size.text_size = self._size.size
        self._name.pos = (self.x + dp(50), self.y)
        self._name.size = (max(dp(20), self.width - dp(150)), self.height)
        self._name.text_size = self._name.size


from kivy.uix.filechooser import FileChooserLayout                    # noqa: E402
from kivy.uix.recycleboxlayout import RecycleBoxLayout                # noqa: E402
from kivy.uix.recyclegridlayout import RecycleGridLayout              # noqa: E402
from kivy.uix.recycleview import RecycleView                          # noqa: E402
from kivy.uix.recycleview.views import RecycleDataViewBehavior        # noqa: E402


class VTile(RecycleDataViewBehavior, IconEntry):
    def refresh_view_attrs(self, rv, index, data):
        self.fill(data)


class VRow(RecycleDataViewBehavior, RowEntry):
    def refresh_view_attrs(self, rv, index, data):
        self.fill(data)


class VirtualLayout(FileChooserLayout):
    """The folder as a recycled list: tiles or rows are built only for what is on screen,
    so a folder with tens of thousands of files opens as quickly as one with ten."""
    VIEWNAME = "virtual"

    def __init__(self, tiles=True, **kw):
        super().__init__(**kw)
        self.tiles = tiles
        self.rv = RecycleView(do_scroll_x=False, bar_width=dp(10), scroll_type=["bars", "content"])
        if tiles:
            lay = RecycleGridLayout(cols=3, default_size=(dp(104), dp(118)),
                                    default_size_hint=(None, None), size_hint_y=None,
                                    padding=dp(8), spacing=dp(6))
            def fit(w, v):
                k = tile_scale(v)
                wide = dp(104) * k
                if v < dp(NARROW_BAR):         # a phone: three across, a little narrower
                    wide = max(dp(92), min(dp(104), (v - dp(16)) / 3 - dp(7)))   # 1 to spare for rounding
                if abs(lay.default_width - wide) > 0.5:     # only a real change: a
                    lay.default_size = (wide, dp(118) * k)  # relayout moves the scroll
                lay.cols = max(1, int((v - dp(16)) // (wide + dp(6))))
            self.rv.bind(width=fit)
        else:
            lay = RecycleBoxLayout(orientation="vertical", default_size=(None, dp(44)),
                                   default_size_hint=(1, None), size_hint_y=None,
                                   padding=dp(4), spacing=dp(2))
        lay.bind(minimum_height=lay.setter("height"))
        self.rv.add_widget(lay)
        self.rv.viewclass = VTile if tiles else VRow       # after the layout is in
        self.add_widget(self.rv)
        if not _is_android():
            from kivy.core.window import Window
            Window.bind(mouse_pos=self._hover)
        self._msg = Label(text="", font_size=sp(13), color=(0.8, 0.8, 0.8, 1), size_hint=(None, None),
                          halign="center")
        self._msg.bind(texture_size=lambda w, s: setattr(w, "size", (s[0] + dp(16), s[1] + dp(8))))
        with self._msg.canvas.before:           # readable over the files
            self._msg_bg = Color(0.08, 0.09, 0.11, 0)
            box = Rectangle()
        self._msg.bind(pos=lambda w, v: setattr(box, "pos", v),
                       size=lambda w, v: setattr(box, "size", v))
        self.add_widget(self._msg)
        self.bind(pos=self._center_msg, size=self._center_msg)
        self._msg.bind(size=self._center_msg)

    def _hover(self, window, pos):
        lay = self.rv.layout_manager
        if lay is None or self.get_root_window() is None:
            return
        inside = self.rv.collide_point(*self.rv.to_widget(*pos))
        for tile in lay.children:
            tile.hovered = inside and tile.collide_point(*tile.to_widget(*pos))

    def _center_msg(self, *a):
        self._msg.center = (self.center_x, self.y + self.height * 0.55)

    def set_message(self, text):
        self._msg.text = text
        self._msg_bg.a = 0.9 if text else 0

    def set_data(self, items):
        self.rv.data = items
        self.rv.scroll_y = 1

    @property
    def data(self):
        return self.rv.data

    def refresh_selection(self):
        self.rv.refresh_from_data()


def _slim_progress_cls():
    """Opening a big folder: a thin bar at the bottom while the files appear, instead of
    Kivy's black screen that hides them and blocks every touch."""
    from kivy.uix.filechooser import FileChooserProgressBase
    from kivy.uix.progressbar import ProgressBar

    class SlimProgress(FileChooserProgressBase):
        def __init__(self, **kw):
            super().__init__(**kw)
            self._bar = BoxLayout(size_hint=(1, None), height=dp(34), spacing=dp(6),
                                  padding=(dp(6), dp(2)), pos_hint={"x": 0, "y": 0})
            with self._bar.canvas.before:
                Color(0.08, 0.1, 0.14, 0.92)
                self._bg = RoundedRectangle(radius=[dp(6)])
            self._bar.bind(pos=lambda w, v: setattr(self._bg, "pos", v),
                           size=lambda w, v: setattr(self._bg, "size", v))
            self._lab = Label(text="", font_size=sp(11), size_hint_x=None, width=dp(200),
                              halign="left", valign="middle")
            self._lab.bind(size=lambda i, s: setattr(i, "text_size", s))
            self._pb = ProgressBar(max=1, value=0)
            stop = Button(text="Stop", size_hint_x=None, width=dp(60), font_size=sp(12))
            stop.bind(on_release=lambda *a: self.cancel())
            for w in (self._lab, self._pb, stop):
                self._bar.add_widget(w)
            self.add_widget(self._bar)
            for name in ("index", "total"):
                self.bind(**{name: self._sync})
            self._sync()

        def _sync(self, *a):
            self._pb.max, self._pb.value = max(1, self.total), self.index
            self._lab.text = f"Opening folder... {self.index} / {self.total}"

        def on_touch_down(self, touch):
            return self._bar.on_touch_down(touch) if self._bar.collide_point(*touch.pos) else False

        def on_touch_move(self, touch):
            return self._bar.on_touch_move(touch) if self._bar.collide_point(*touch.pos) else False

        def on_touch_up(self, touch):
            return self._bar.on_touch_up(touch) if self._bar.collide_point(*touch.pos) else False
    return SlimProgress


class _FindInput(TextInput):
    on_escape = None

    def keyboard_on_key_down(self, window, keycode, text, modifiers):
        if keycode[0] == 27 and self.on_escape:
            self.on_escape()
            return True
        return super().keyboard_on_key_down(window, keycode, text, modifiers)


class SearchBar(BoxLayout):
    """Ctrl+F, like the find bar in a browser: a small box under the list. "This folder"
    narrows the list as you type; "Everywhere" searches the whole storage and lists matches."""

    def __init__(self, chooser, **kw):
        super().__init__(size_hint_y=None, height=0, opacity=0, disabled=True, spacing=dp(4), **kw)
        self._chooser = chooser
        self._everywhere = False
        self._ev = None
        self._stop = threading.Event()
        self._input = _FindInput(multiline=False, write_tab=False, font_size=sp(13),
                                 hint_text="Search file names", padding=(dp(8), dp(10)))
        self._input.on_escape = self.hide
        self._input.bind(text=self._typed, on_text_validate=lambda *a: self._enter())
        self._scope = Button(text="This folder", size_hint_x=None, width=dp(110), font_size=sp(12))
        self._scope.bind(on_release=lambda *a: self._flip())
        close = Button(text="x", size_hint_x=None, width=dp(40))
        close.bind(on_release=lambda *a: self.hide())
        for w in (self._input, self._scope, close):
            self.add_widget(w)
        # A search belongs to the folder it was typed in: left on, the next folder
        # looks as if its files were gone.
        chooser.bind(path=self._moved)

    def _moved(self, *a):
        if self._input.text and not self._everywhere:
            if self._ev:
                self._ev.cancel()
            self._input.text = ""
            self._apply("")

    @property
    def shown(self):
        return self.height > 0

    def show(self):
        self.height, self.opacity, self.disabled = dp(40), 1, False
        Clock.schedule_once(lambda dt: setattr(self._input, "focus", True), 0.1)

    def hide(self):
        self._stop.set()
        self.height, self.opacity, self.disabled = 0, 0, True
        self._input.text = ""
        self._apply("")

    def toggle(self):
        self.hide() if self.shown else self.show()

    def _flip(self):
        self._everywhere = not self._everywhere
        self._scope.text = "Everywhere" if self._everywhere else "This folder"
        self._apply("" if self._everywhere else self._input.text)
        self._input.focus = True

    def _apply(self, query):
        if getattr(self._chooser, "_query", "") != query:
            self._chooser._query = query
            self._chooser._trigger_update()

    def _typed(self, *a):
        if self._everywhere:
            return
        if self._ev:
            self._ev.cancel()
        text = self._input.text
        self._ev = Clock.schedule_once(lambda dt: self._apply(text.strip()), 0.25)

    def _enter(self):
        if self._everywhere and self._input.text.strip():
            self._search_everywhere(self._input.text.strip())

    def _root(self):
        c = self._chooser
        if c.rootpath:
            return c.rootpath
        return shared_storage_root()

    def _search_everywhere(self, query):
        self._stop = stop = threading.Event()
        words = query.lower().split()
        found = []
        state = {"done": False, "shown": 0}
        col = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        col.bind(minimum_height=col.setter("height"))
        scroll = ScrollView()
        scroll.add_widget(col)
        info = Label(text="Searching...", size_hint_y=None, height=dp(24), font_size=sp(12))
        box = BoxLayout(orientation="vertical", spacing=dp(4), padding=dp(6))
        for w in (info, scroll):
            box.add_widget(w)
        close = Button(text="Close", size_hint_y=None, height=dp(42))
        box.add_widget(close)
        pop = Popup(title=f"Search: {query}", content=box, size_hint=(0.94, 0.9))

        def finish(*a):
            stop.set()
            pop.dismiss()
        close.bind(on_release=finish)
        pop.bind(on_dismiss=lambda *a: stop.set())

        def work():
            deadline = time() + 40
            for folder, dirs, files in os.walk(self._root()):
                if stop.is_set() or time() > deadline or len(found) >= 300:
                    break
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for name in dirs + files:
                    low = name.lower()
                    if not name.startswith(".") and all(w in low for w in words):
                        found.append((os.path.join(folder, name), name in dirs))
            state["done"] = True

        def refresh(dt):
            for path, isdir in found[state["shown"]:state["shown"] + 60]:
                b = Button(text=f"{os.path.basename(path)}\n[size=10sp]{os.path.dirname(path)}[/size]",
                           markup=True, size_hint_y=None, height=dp(48), font_size=sp(12),
                           halign="left", shorten=True)
                b.bind(on_release=lambda w, p=path, d=isdir: (finish(), self._open_result(p, d)))
                col.add_widget(b)
                state["shown"] += 1
            more = state["shown"] < len(found)
            info.text = (f"{len(found)} found" + ("" if state["done"] else ", still looking..."))
            if state["done"] and not more and not found:
                info.text = "Nothing found."
            return not (state["done"] and not more) and not stop.is_set()

        threading.Thread(target=work, daemon=True).start()
        Clock.schedule_interval(refresh, 0.3)
        pop.open()

    def _open_result(self, path, isdir):
        c = self._chooser
        if isdir:
            c.path = path
            c.selection = [path] if c.dirselect else []
        else:
            c.path = os.path.dirname(path)
            Clock.schedule_once(lambda dt: setattr(c, "selection", [path]), 0.3)


def _find_key(window, key, scancode, codepoint, modifiers):
    """Ctrl+F in whichever picker is on screen."""
    if key == 102 and "ctrl" in modifiers:
        for ref in reversed(_ACTIVE):
            c = ref()
            if c is not None and c.get_root_window() is not None:
                c.toggle_search()
                return True
    return False


def _bind_find_key():
    from kivy.core.window import Window
    if getattr(Window, "_srboli_find", False):
        return
    Window._srboli_find = True
    Window.bind(on_key_down=_find_key)


# ── desktop: right-click "New folder / New file" ──────────────────────────
def valid_new_name(folder, name):
    """(clean name, None) or (None, why) for a file or folder to create in
    `folder`."""
    n = (name or "").strip()
    if not n:
        return None, "Type a name."
    if n in (".", "..") or any(c in n for c in "/\\\0") or n.endswith((" ", ".")):
        return None, "That name can't be used."
    if os.path.lexists(os.path.join(folder, n)):
        return None, "Something with that name already exists."
    return n, None


def create_item(folder, name, kind):
    """Make an empty file or a folder. Returns (path, None) or (None, why)."""
    n, why = valid_new_name(folder, name)
    if why:
        return None, why
    path = os.path.join(folder, n)
    try:
        if kind == "folder":
            os.mkdir(path)
        else:
            with open(path, "x"):
                pass
    except OSError as e:
        return None, e.strerror or "Could not create it."
    return path, None


def _ask_new_item(chooser, kind):
    box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(10))
    inp = TextInput(multiline=False, write_tab=False, font_size=sp(14),
                    size_hint_y=None, height=dp(40),
                    hint_text="Name of the new " + kind,
                    text="New folder" if kind == "folder" else "New file.txt")
    msg = Label(text="", font_size=sp(12), size_hint_y=None, height=dp(22),
                color=(1, 0.6, 0.4, 1))
    row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
    ok = Button(text="Create")
    cancel = Button(text="Cancel")
    for w in (cancel, ok):
        row.add_widget(w)
    for w in (inp, msg, row):
        box.add_widget(w)
    pop = Popup(title="New " + kind, content=box, size_hint=(None, None),
                size=(dp(360), dp(200)), auto_dismiss=True)

    def create(*_):
        path, why = create_item(chooser.path, inp.text, kind)
        if why:
            msg.text = why
            return
        pop.dismiss()
        try:
            chooser._update_files()          # list the new item
        except Exception:
            pass
        if kind == "file" and os.path.isfile(path):
            chooser.selection = [path]

    ok.bind(on_release=create)
    cancel.bind(on_release=lambda *a: pop.dismiss())
    inp.bind(on_text_validate=create)
    pop.open()
    Clock.schedule_once(lambda dt: (setattr(inp, "focus", True),
                                    inp.select_all()), 0.15)


def _context_menu(chooser):
    box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
    pop = Popup(title="This folder", content=box, size_hint=(None, None),
                size=(dp(260), dp(190)))
    for text, fn in (("New folder", lambda: _ask_new_item(chooser, "folder")),
                     ("New file", lambda: _ask_new_item(chooser, "file")),
                     ("Refresh", lambda: chooser._update_files())):
        b = Button(text=text, font_size=sp(14))
        b.bind(on_release=lambda inst, f=fn: (pop.dismiss(), f()))
        box.add_widget(b)
    pop.open()


class _Extras:
    """What every picker in the app gets on top of Kivy's: the path bar, the preview, the
    search bar, a List / Icons switch, sorting, and a lighter way of opening big folders."""
    _gen = 0
    _query = ""
    _pushed = -1
    _mode = "icon"            # what the user asked for: "icon" tiles or "list"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.sort_func = self._sorted
        try:
            self.progress_cls = _slim_progress_cls()
        except Exception:
            pass

    # sorting
    def _sorted(self, files, fs):
        mode = SORT[0]

        def stat(f):
            try:
                return os.stat(f)
            except OSError:
                return None

        def key(f):
            name = os.path.basename(f).lower()
            if mode == "name":
                return (name,)
            st = stat(f)
            if mode == "date":
                return (-(st.st_mtime if st else 0), name)
            if mode == "size":
                return (-(st.st_size if st else 0), name)
            return (os.path.splitext(name)[1], name)
        dirs = sorted((f for f in files if fs.is_dir(f)),
                      key=(lambda f: os.path.basename(f).lower()) if mode in ("name", "size", "type") else key)
        return dirs + sorted((f for f in files if not fs.is_dir(f)), key=key)

    # search (the names that do not match are left out of the list)
    def _apply_filters(self, files):
        files = super()._apply_filters(files)
        words = self._query.lower().split()
        if words:
            files = [f for f in files if all(w in os.path.basename(f).lower() for w in words)]
        return files

    def toggle_search(self):
        bar = getattr(self, "_search", None)
        if bar is not None:
            bar.toggle()

    # which layout shows the folder: the recycled tiles / rows (any size), or Kivy's tree,
    # which can open folders inside the list but builds every line, so only small folders
    def _show(self, kind):
        from kivy.uix.filechooser import FileChooserListLayout
        cache = self.__dict__.setdefault("_layouts", {})
        if "tree" not in cache and getattr(self.layout, "VIEWNAME", "") == "list":
            cache["tree"] = self.layout
        if kind not in cache:
            cache[kind] = (FileChooserListLayout(controller=self) if kind == "tree"
                           else VirtualLayout(tiles=(kind == "tiles"), controller=self))
        new = cache[kind]
        if self.layout is not new:
            if self.layout is not None:
                self.remove_widget(self.layout)
            self.add_widget(new, index=len(self.children))
            self.layout = new
        return new

    def set_view(self, mode):
        self._mode = mode
        self._trigger_update()

    def view_text(self):
        """What the View button says."""
        if self._mode == "icon":
            return "Icons"
        return "List (big folder)" if getattr(self.layout, "VIEWNAME", "") == "virtual" else "List"

    def entry_touched(self, entry, touch):
        # Shift+click where several can be picked: everything from the last click to here
        if self.multiselect and "button" in touch.profile and touch.button == "left" \
                and "shift" in (getattr(Window, "modifiers", None) or []):
            order = list(self.files)
            if entry.path in order and getattr(self, "_anchor", None) in order:
                a, b = sorted((order.index(self._anchor), order.index(entry.path)))
                for path in order[a:b + 1]:
                    if path not in self.selection and (
                            self.dirselect or not self.file_system.is_dir(path)):
                        self.selection.append(path)
                return None
        if "button" not in touch.profile or not str(touch.button).startswith("scroll"):
            self._anchor = entry.path
        return super().entry_touched(entry, touch)

    def _update_item_selection(self, *args):
        super()._update_item_selection(*args)
        if hasattr(self.layout, "refresh_selection"):
            self.layout.refresh_selection()

    # opening a folder: entries appear while it loads, and only the newest load counts
    def _stop_loading(self):
        """End Kivy's own piece-by-piece load: left running, it would hand its entries to
        whichever view is shown next (the recycled ones cannot take them)."""
        ev = self._create_files_entries_ev
        if ev is not None:
            ev.cancel()
        self._gitems = self._gitems_gen = self._gitems_parent = None
        self._hide_progress()

    # the list view of a small folder is Kivy's own, which has names only
    def on_entry_added(self, node, parent=None):
        _add_icon(node, self)
        super().on_entry_added(node, parent)

    def on_subentry_to_entry(self, subentry, entry):
        _add_icon(subentry, self)
        super().on_subentry_to_entry(subentry, entry)

    def entry_subselect(self, entry):
        # the arrow beside a big folder opens it: the tree builds every line, slowly
        try:
            big = len(os.listdir(entry.path)) > TREE_LIMIT
        except OSError:
            big = False
        if big:
            self.path = entry.path
        else:
            super().entry_subselect(entry)

    def _update_files(self, *args, **kwargs):
        self._gen += 1
        self._pushed = -1
        if kwargs.get("parent") is not None:        # a folder opened inside the tree
            return super()._update_files(*args, **kwargs)
        self._stop_loading()
        if self._mode == "list":
            try:
                small = len(os.listdir(os.path.expanduser(self.path))) <= TREE_LIMIT
            except OSError:
                small = True
            kind = "tree" if small else "rows"
        else:
            kind = "tiles"
        layout = self._show(kind)
        if kind == "tree":
            return super()._update_files(*args, **kwargs)
        self._items = []
        self._read_folder(layout)

    # ---- reading a folder on a worker thread, for the recycled views ----
    def _is_root(self, path):
        if self.rootpath:
            return os.path.realpath(path) == os.path.realpath(self.rootpath)
        if os.name == "nt":
            return os.path.splitdrive(path)[1] in (os.sep, os.altsep)
        return os.path.normpath(path) == os.sep

    def _vsorted(self, rows):
        mode = SORT[0]
        dirs = [r for r in rows if r["isdir"]]
        files = [r for r in rows if not r["isdir"]]
        low = lambda r: r["name"].lower()
        key = {"name": low,
               "date": lambda r: (-r["mtime"], low(r)),
               "size": lambda r: (-r["size"], low(r)),
               "type": lambda r: (os.path.splitext(low(r))[1], low(r))}[mode]
        return sorted(dirs, key=low if mode != "date" else key) + sorted(files, key=key)

    def _read_folder(self, layout):
        gen = self._gen
        path = os.path.abspath(os.path.expanduser(self.path))
        if self.rootpath and not os.path.realpath(path).startswith(os.path.realpath(self.rootpath)):
            self.path = self.rootpath
            return
        if getattr(layout, "shown_path", None) != path:     # not the last folder's tiles
            layout.set_data([])
            layout.shown_path = path
        layout.set_message("Reading folder...")
        me = weakref.ref(self)
        fs = self.file_system

        def work():
            found, last = [], time()
            try:
                with os.scandir(path) as it:
                    for e in it:
                        if gen != (me()._gen if me() else -1):
                            return
                        found.append(e)
                        if time() - last > 0.15:
                            last = time()
                            n = len(found)
                            Clock.schedule_once(lambda dt: layout.set_message(f"Reading folder... {n} items"))
            except OSError:
                Clock.schedule_once(lambda dt: me() and me()._loaded(gen, layout, [], 0, "Can't read this folder."))
                return
            ctrl = me()
            if ctrl is None:
                return
            def isdir_of(e):
                try:
                    return e.is_dir()           # from the listing itself: no extra disk read
                except OSError:
                    return False

            # sorted by name, the order is known before any file is looked at, so the
            # first rows show at once and the rest follow
            early = SORT[0] == "name"
            if early:
                found.sort(key=lambda e: (not isdir_of(e), e.name.lower()))
            rows, last = [], 0.0
            for start in range(0, len(found), CHUNK):
                if gen != (me()._gen if me() else -1):
                    return
                part = found[start:start + CHUNK]
                kept = set(ctrl._apply_filters([e.path for e in part]))
                for e in part:
                    if e.path not in kept or (not ctrl.show_hidden and fs.is_hidden(e.path)):
                        continue
                    try:
                        st = e.stat()
                        rows.append({"path": e.path, "name": e.name, "isdir": isdir_of(e),
                                     "size": st.st_size, "mtime": st.st_mtime})
                    except OSError:
                        rows.append({"path": e.path, "name": e.name, "isdir": False,
                                     "size": 0, "mtime": 0})
                done = start + len(part)
                if done < len(found) and time() - last > 0.6:
                    last = time()
                    shown = ctrl._vdata(rows, path) if early and rows else None

                    def partly(dt, data=shown, d=done):
                        if not me() or gen != me()._gen or me().layout is not layout:
                            return
                        if data:
                            layout.set_data(data)
                        layout.set_message(f"Reading folder... {d} of {len(found)}")
                    Clock.schedule_once(partly)
            rows = ctrl._vsorted(rows)
            data = ctrl._vdata(rows, path)               # built here, so the window does not wait for it
            Clock.schedule_once(lambda dt: me() and me()._loaded(gen, layout, data, len(rows), ""))
        threading.Thread(target=work, daemon=True).start()

    def _vdata(self, rows, path):
        from core import preview_core
        ref = weakref.ref(self)
        data = []
        if not self._is_root(path):
            data.append({"path": os.path.dirname(path), "name": "../", "isdir": True,
                         "controller": ref, "get_nice_size": lambda: ""})
        for r in rows[:MAX_ROWS]:
            n = "" if r["isdir"] else preview_core.size_text(r["size"])
            data.append({"path": r["path"], "name": r["name"], "isdir": r["isdir"],
                         "controller": ref, "get_nice_size": (lambda n=n: n)})
        return data

    def _loaded(self, gen, layout, data, total, error):
        if gen != self._gen or self.layout is not layout:
            return
        layout.set_data(data)
        self.files[:] = [d["path"] for d in data if d["name"] != "../"]
        if error:
            layout.set_message(error)
        elif total == 0:
            layout.set_message("No matching files." if self._query else "Empty folder")
        elif total > MAX_ROWS:
            layout.set_message(f"Showing the first {MAX_ROWS} of {total}. Search or sort to find the rest.")
        else:
            layout.set_message("")

    def _create_files_entries(self, *args):
        if self._gitems_parent is not None:         # a folder opened inside the tree: Kivy's way
            return super()._create_files_entries(*args)
        start, finished, index, total, count, new = time(), False, 1, 1, 1, []
        while time() - start < 0.05 or count < 10:
            try:
                index, total, item = next(self._gitems_gen)
                new.append(item)
                count += 1
            except (StopIteration, TypeError):
                finished = True
                break
        if self._pushed < 0:
            self.dispatch("on_entries_cleared")
            self._pushed = 0
        self._items = self._gitems
        for item in new:
            self._gitems.append(item)
            self.dispatch("on_entry_added", item, None)
        self._pushed += len(new)
        if not finished:
            self._show_progress()
            self._progress.total = total
            self._progress.index = index
            return True
        self.files[:] = self._get_file_paths(self._items)
        self._hide_progress()
        self._gitems = None
        self._gitems_gen = None
        ev = self._create_files_entries_ev
        if ev is not None:
            ev.cancel()
        return False

    def on_parent(self, inst, parent):
        if parent is None:
            self._active_ref = None
            for r in list(_ACTIVE):
                if r() is self or r() is None:
                    _ACTIVE.remove(r)
            return
        if (getattr(self, "_pathbar_done", False) or not isinstance(parent, BoxLayout)
                or parent.orientation != "vertical"):
            return
        self._pathbar_done = True
        _ACTIVE.append(weakref.ref(self))
        _bind_find_key()

        # Deferred: Widget.add_widget sets .parent BEFORE it inserts the child, so
        # adding the bars right here would land them in the wrong slot. One frame
        # later the layout is stable.
        def _add(dt):
            try:
                if self.parent is parent:
                    self._search = SearchBar(self)
                    parent.add_widget(self._search, index=parent.children.index(self))
                    parent.add_widget(PreviewBar(self), index=parent.children.index(self))
                    bar = PathBar(self)
                    parent.add_widget(bar, index=len(parent.children))
                    if VIEW[0] and VIEW[0] != self._mode:
                        self.set_view(VIEW[0])
                    bar._refresh_ctl()
                    self.bind(layout=lambda *a: bar._refresh_ctl())
            except Exception as exc:
                print(f"pathbar skipped: {exc}")
        Clock.schedule_once(_add, 0)


def install():
    """Replace kivy's FileChooserIconView with the path-bar subclass.
    Safe to call twice. Call before screens are imported."""
    global _installed
    if _installed:
        return
    import kivy.uix.filechooser as fc
    _Orig = fc.FileChooserIconView

    class FileChooserIconView(_Extras, _Orig):
        def _ghost(self, kind, touch=None):
            """True if this entry event repeats the previous one - one tap
            arriving twice (as a finger touch and as the mouse event Android
            makes from it). A repeat from the OTHER input device is a ghost
            for up to 0.6 s, since the list scrolls and holds the real touch
            back for scroll_timeout; a repeat from the same device only within
            0.15 s. Android only (on desktop a quick double-click is real)."""
            if not _is_android():
                return False
            import time as _t
            from core import tap_guard
            now = _t.monotonic()
            dev = getattr(touch, "device", "")
            last = getattr(self, "_ghost_" + kind, (0.0, ""))
            setattr(self, "_ghost_" + kind, (now, dev))
            return tap_guard.is_ghost(now - last[0], dev, last[1])

        def _desktop_click(self, entry, touch):
            """Desktop: one click only SELECTS, a double-click opens (the
            usual file-manager habit). Stock Kivy opens a folder on a single
            click. Returns True when the click was handled here."""
            if getattr(touch, "button", "left") == "right":
                return True                  # the right button opens the menu
            if not self.file_system.is_dir(entry.path):
                return False                 # files: stock (select, double = submit)
            if getattr(touch, "is_double_tap", False):
                self.open_entry(entry)
            elif self.dirselect:
                return False                 # a folder picker selects the folder
            return True

        def on_touch_down(self, touch):
            if (not _is_android() and getattr(touch, "button", "") == "right"
                    and self.collide_point(*touch.pos)):
                _context_menu(self)
                return True
            return super().on_touch_down(touch)

        def entry_touched(self, entry, touch):
            if self._ghost("touched", touch):
                return False
            if not _is_android() and not self._is_scroll(touch) \
                    and self._desktop_click(entry, touch):
                return False if getattr(touch, "button", "") == "right" else None
            return super().entry_touched(entry, touch)

        @staticmethod
        def _is_scroll(touch):
            return ("button" in touch.profile and touch.button in (
                "scrollup", "scrolldown", "scrollleft", "scrollright"))

        def entry_released(self, entry, touch):
            if self._ghost("released", touch):
                return False
            if (not _is_android() and not self._is_scroll(touch)
                    and self.file_system.is_dir(entry.path)):
                return False                 # opening is decided on touch down
            # Folder pickers (dirselect=True): stock behaviour is tap =
            # select, DOUBLE tap = open - on a phone that meant a dead second
            # tap and an unreliable double tap. Now one tap opens the folder
            # (Select then uses the folder you are in). File pickers already
            # open folders on a single tap in stock Kivy, so leave them.
            try:
                if ("button" in touch.profile and touch.button in (
                        "scrollup", "scrolldown", "scrollleft",
                        "scrollright")):
                    return False
                if self.dirselect and not self.multiselect and \
                        self.file_system.is_dir(entry.path):
                    self.open_entry(entry)
                    return
            except Exception:
                pass
            return super().entry_released(entry, touch)

    _OrigList = fc.FileChooserListView

    class FileChooserListView(_Extras, _OrigList):
        _mode = "list"

    fc.FileChooserListView = FileChooserListView
    fc.FileChooserIconView = FileChooserIconView
    _installed = True
