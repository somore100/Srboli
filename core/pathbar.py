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

import os

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.textinput import TextInput

from core.android_storage import shared_storage_root

_installed = False
PREVIEW_ON = lambda: True        # main.py swaps in the Settings switch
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


class PathBar(BoxLayout):
    def __init__(self, chooser, **kw):
        super().__init__(orientation="vertical", size_hint_y=None,
                         height=dp(40) + dp(34) + dp(18), **kw)
        self._chooser = chooser

        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self._input = TextInput(
            multiline=False, write_tab=False, font_size=sp(13),
            hint_text="Type or paste a folder path",
            foreground_color=(1, 1, 1, 1), hint_text_color=(0.6, 0.6, 0.6, 1),
            background_color=(0.12, 0.12, 0.12, 1),
            cursor_color=(0.4, 0.75, 1, 1), padding=(dp(8), dp(10)))
        self._input.bind(on_text_validate=lambda *a: self._go())
        go = Button(text="Go", size_hint_x=None, width=dp(56), font_size=sp(13))
        go.bind(on_release=lambda *a: self._go())
        self._paste_btn = Button(text="Paste", font_size=sp(12),
                                 background_color=(0.2, 0.35, 0.5, 1))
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
                                background_color=(0.2, 0.35, 0.5, 1))
        self._back.bind(on_release=lambda *a: self._nav(-1))
        self._fwd.bind(on_release=lambda *a: self._nav(1))
        self._mode_btn.bind(on_release=lambda *a: self._toggle_mode())
        for w in (self._back, self._fwd, self._mode_btn, self._input, go):
            row.add_widget(w)
        self.add_widget(row)

        self._chips = BoxLayout(size_hint_y=None, height=dp(34),
                                spacing=dp(4))
        self.add_widget(self._chips)

        self._status = Label(text="", font_size=sp(11), size_hint_y=None,
                             height=dp(18), halign="left", valign="middle",
                             color=(1, 0.6, 0.4, 1))
        self._status.bind(size=lambda i, s: setattr(i, "text_size", s))
        self.add_widget(self._status)

        self._build_chips()
        chooser.bind(path=self._sync)
        self._sync()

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
        for label, p in targets[:5]:
            b = Button(text=label, font_size=sp(12), shorten=True,
                       background_color=(0.25, 0.25, 0.25, 1))
            b.bind(on_release=lambda inst, pp=p: self._open(pp))
            self._chips.add_widget(b)
        self._chips.add_widget(self._paste_btn)

    # behaviour ---------------------------------------------------------
    def _open(self, path):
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
            self._status.text = "Clipboard is empty"

    def _go(self):
        p = _clean(self._input.text)
        if not p:
            return
        if os.path.isfile(p):
            folder = os.path.dirname(p)
            self._chooser.path = folder
            Clock.schedule_once(
                lambda dt: setattr(self._chooser, "selection", [p]), 0.2)
            return
        state = folder_state(p)
        if state == "missing":
            self._status.text = "Not found: " + p
            return
        if state == "denied":
            self._status.text = ("No permission to read this folder"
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
            self._status.text = bad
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
        self._status.text = {
            "ok": "", "empty": empty,
            "denied": "Can't read this folder (no permission?)",
            "missing": "Folder not found"}.get(state, "")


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
        if not PREVIEW_ON() or not sel:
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


def install():
    """Replace kivy's FileChooserIconView with the path-bar subclass.
    Safe to call twice. Call before screens are imported."""
    global _installed
    if _installed:
        return
    import kivy.uix.filechooser as fc
    _Orig = fc.FileChooserIconView

    class FileChooserIconView(_Orig):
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

        def on_parent(self, inst, parent):
            if (parent is None or getattr(self, "_pathbar_done", False)
                    or not isinstance(parent, BoxLayout)
                    or parent.orientation != "vertical"):
                return
            self._pathbar_done = True

            # Deferred: Widget.add_widget sets .parent BEFORE it inserts the
            # child, so adding the bar right here would land it in the wrong
            # slot. One frame later the layout is stable.
            def _add(dt):
                try:
                    if self.parent is parent:
                        bar = PathBar(self)
                        parent.add_widget(bar, index=len(parent.children))
                        parent.add_widget(PreviewBar(self),
                                          index=parent.children.index(self))
                except Exception as exc:
                    print(f"pathbar skipped: {exc}")
            Clock.schedule_once(_add, 0)

    fc.FileChooserIconView = FileChooserIconView
    _installed = True
