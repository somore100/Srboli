# screens/vault_screen.py - "Vault": pictures and files kept encrypted, and locking a
# single file with a password. The encryption itself is core/vault_core.py.
import io
import os
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Rectangle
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
from kivy.uix.slider import Slider
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

import app_data
from core import theme
from core import vault_bio as bio
from core import vault_core as V
from core import vault_crypto as vc
from core.android_storage import shared_storage_root
from core.jsonio import read_json, write_json_atomic
from core.video_player_core import is_video
from screens.backup_screen import pick_folder
from screens.scaffold import ToolScreen

TILE = dp(120)
PAGE = 120                      # tiles shown at a time


def _cfg_path():
    return os.path.join(app_data.subdir("vault_state"), "vault_screen.json")


def default_folder():
    """Outside the app where possible, so removing Srboli does not remove the vault."""
    home = shared_storage_root()
    documents = os.path.join(home, "Documents")
    base = documents if os.path.isdir(documents) else home
    if not os.access(base, os.W_OK):
        base = app_data.get_data_dir()
    return os.path.join(base, "Srboli Vault")


def saved_folder():
    """The vault last used. One kept inside Srboli's data moves along with that data."""
    saved = read_json(_cfg_path(), {})
    if saved.get("in_data"):
        return os.path.join(app_data.get_data_dir(), saved["in_data"])
    return saved.get("folder") or default_folder()


def remember_folder(folder):
    inside = os.path.relpath(os.path.abspath(folder), app_data.get_data_dir())
    note = {"folder": folder}
    if not inside.startswith(".."):
        note["in_data"] = inside
    write_json_atomic(_cfg_path(), note)


def goes_with_the_app(folder):
    """True on a phone when removing Srboli would remove this folder too."""
    own = os.environ.get("ANDROID_PRIVATE")
    return bool(own) and os.path.abspath(folder).startswith(os.path.abspath(own) + os.sep)


def _text(text, size=14, height=None, color=None, halign="left"):
    label = Label(text=text, font_size=sp(size), size_hint_y=None, halign=halign, valign="middle")
    if color:
        label.color = color
    if height:
        label.height = dp(height)
        label.bind(size=lambda w, v: setattr(w, "text_size", v))
    else:                                   # as tall as the words need
        label.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                   texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
    return label


def _btn(text, action, height=46, primary=False, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(height), font_size=sp(14), **kw)
    if primary:
        b.background_color = theme.ACCENT
    b.bind(on_release=lambda *a: action())
    return b


def _row(*widgets, height=46):
    row = BoxLayout(size_hint_y=None, height=dp(height), spacing=dp(6))
    for w in widgets:
        row.add_widget(w)
    return row


def _secret(hint, on_enter=None):
    box = TextInput(hint_text=hint, password=True, multiline=False, size_hint_y=None,
                    height=dp(44), font_size=sp(15), write_tab=False)
    if on_enter:
        box.bind(on_text_validate=lambda *a: on_enter())
    return box


def _popup(title, widgets, size=(0.94, None)):
    box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(4))
    for w in widgets:
        box.add_widget(w)
    pop = Popup(title=title, content=box, size_hint=size)
    if size[1] is None:
        def fit(*a):
            pop.height = sum(w.height for w in widgets) + dp(6) * len(widgets) + dp(80)
        for w in widgets:
            w.bind(height=fit)
        fit()
    return pop


def pick_files(title, button, on_pick, filters=(), multi=True):
    chooser = FileChooserIconView(path=shared_storage_root(), multiselect=multi,
                                  filters=list(filters))
    box = BoxLayout(orientation="vertical", spacing=dp(4))
    box.add_widget(chooser)
    pop = Popup(title=title, content=box, size_hint=(0.94, 0.94))

    def use():
        chosen = [p for p in chooser.selection if os.path.isfile(p)]
        if chosen:
            pop.dismiss()
            on_pick(chosen)
    box.add_widget(_btn(button, use, primary=True))
    box.add_widget(_btn("Cancel", pop.dismiss, 40))
    pop.open()
    return pop


class Tile(ButtonBehavior, BoxLayout):
    def __init__(self, entry, **kw):
        super().__init__(orientation="vertical", size_hint=(None, None), size=(TILE, TILE + dp(22)),
                         padding=dp(3), **kw)
        self.entry = entry
        with self.canvas.before:
            Color(0.16, 0.17, 0.21, 1)
            back = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=lambda w, v: setattr(back, "pos", v),
                  size=lambda w, v: setattr(back, "size", v))
        ext = os.path.splitext(entry["name"])[1][1:].upper()[:5] or "FILE"
        self.picture = Label(text=ext, font_size=sp(18), color=(0.6, 0.65, 0.78, 1))
        self.add_widget(self.picture)
        name = Label(text=entry["name"], font_size=sp(11), size_hint_y=None, height=dp(18),
                     shorten=True, shorten_from="center", halign="center", valign="middle")
        name.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.add_widget(name)

    def show_picture(self, data):
        index = self.children.index(self.picture)
        self.remove_widget(self.picture)
        self.picture = Image(texture=CoreImage(io.BytesIO(data), ext="jpg").texture,
                             fit_mode="contain")
        if is_video(self.entry["name"]):    # a frame looks like a photo: say which it is
            mark = Label(text="VIDEO", font_size=sp(10), bold=True, outline_width=2,
                         outline_color=(0, 0, 0, 1), size=(dp(44), dp(16)))
            self.picture.bind(pos=lambda w, v: setattr(mark, "pos", v))
            self.picture.add_widget(mark)
        self.add_widget(self.picture, index=index)


class VaultScreen(ToolScreen):
    title = "Vault"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.vault = None
        self.tab = "vault"
        self.folder = saved_folder()
        self.message = ""
        self.busy = False
        self.shown = PAGE
        self.fields = []
        self._session = 0              # goes up on every lock: late answers are dropped
        self._thumbs = None
        self.playing_outside = False    # the phone's video player is over the app
        V.clear_played()
        app = App.get_running_app()
        if app is not None:
            app.bind(on_pause=self._app_paused, on_resume=self._app_resumed,
                     on_stop=lambda *a: V.clear_played())
        self.draw()

    def _app_paused(self, *a):
        if not self.playing_outside:        # our own player covers the app: stay open
            self.lock()                     # leaving the app locks it

    def _app_resumed(self, *a):
        if self.playing_outside:
            self.playing_outside = False
            V.clear_played()
            if bio.player_was_left():
                self.lock()

    # ── common ──
    def on_pre_enter(self, *a):
        folder = saved_folder()                      # the data folder may have moved
        if folder != self.folder and self.vault is None:
            self.folder = folder
            self.draw()

    def on_leave(self, *a):
        self.lock()

    def lock(self):
        self._session += 1
        self._stop_thumbs()
        was_open = self.vault is not None
        self.vault, self.busy, self.message = None, False, ""
        if was_open:
            for child in list(Window.children):      # nothing decrypted stays on screen
                if isinstance(child, Popup):
                    child.dismiss(animation=False)
        self.playing_outside = False
        V.clear_played()
        self.draw()
        return None                     # never stops the app from pausing

    def say(self, message):
        self.message = message
        self.status.text = message

    def run(self, what, work, done):
        """work() off the screen's thread, then done(result) back on it."""
        if self.busy:
            return
        self.busy = True
        self.say(what)
        session = self._session

        def finish(result, error):
            if session != self._session:
                return
            self.busy = False
            if error is None:
                self.say("")
                done(result)
            elif isinstance(error, V.WrongKey):
                self.say("That is not right. Check it and try again.")
            else:
                self.say(str(error))

        def job():
            try:
                result, error = work(), None
            except Exception as e:
                result, error = None, e
            Clock.schedule_once(lambda dt: finish(result, error))
            vc.leave()
        vc.prepare()
        threading.Thread(target=job, daemon=True).start()

    def draw(self):
        self._stop_thumbs()
        body = self.body
        body.clear_widgets()
        tabs = []
        for key, text in (("vault", "My vault"), ("file", "Lock one file")):
            b = _btn(text, lambda key=key: self.switch(key), 42, primary=self.tab == key)
            tabs.append(b)
        body.add_widget(_row(*tabs, height=42))
        self.status = _text(self.message, 13, 36, color=(0.95, 0.85, 0.55, 1))
        missing = vc.available()
        if missing:
            body.add_widget(_text(missing))
            body.add_widget(Widget())
            return
        if self.tab == "file":
            self._draw_single()
        elif self.vault is not None:
            self._draw_open()
        elif V.exists(self.folder):
            self._draw_locked()
        else:
            self._draw_new()

    def switch(self, tab):
        self.tab, self.message = tab, ""
        self.draw()

    # ── no vault yet ──
    def _folder_row(self):
        where = _text(f"Kept in: {self.folder}", 12, 40)
        where.shorten, where.shorten_from = True, "left"
        change = _btn("Change", lambda: pick_folder("Where the vault lives", self.folder,
                                                    self.use_folder), 40,
                      size_hint_x=None, width=dp(96))
        return _row(where, change, height=40)

    def use_folder(self, picked):
        """A vault already there is opened; otherwise one goes in a folder of its own."""
        if not V.exists(picked) and os.path.basename(picked) != "Srboli Vault":
            picked = os.path.join(picked, "Srboli Vault")
        self.folder, self.message = picked, ""
        remember_folder(picked)
        self.draw()

    def _draw_new(self):
        body = self.body
        body.add_widget(_text("Pictures and files you put here are encrypted. Choose a "
                              f"password of at least {V.MIN_PASSWORD} characters."))
        first = _secret("Password")
        second = _secret("The same password again", lambda: self.create(first.text, second.text))
        self.fields = [first, second]
        body.add_widget(first)
        body.add_widget(second)
        body.add_widget(_btn("Create the vault", lambda: self.create(first.text, second.text),
                             54, primary=True))
        body.add_widget(self.status)
        body.add_widget(Widget())
        body.add_widget(self._folder_row())

    def create(self, password, again):
        if password != again:
            return self.say("The two passwords differ.")

        def done(result):
            self.vault, recovery = result
            remember_folder(self.folder)
            self.draw()
            self.show_recovery(recovery)
        self.run("Creating...", lambda: V.Vault.create(self.folder, password), done)

    def show_recovery(self, key):
        """The one time the recovery key can be seen."""
        words = _text("Forgot your password? This recovery key is the only other way in. "
                      "Keep it somewhere safe, not inside the vault. It is shown only now.")
        half = len(key) // 2                  # four groups to a line
        code = TextInput(text=f"{key[:half + 1]}\n{key[half + 1:]}", readonly=True, multiline=True, size_hint_y=None, height=dp(68),
                         font_size=sp(17), halign="center")
        note = _text("", 12, 30)

        def copy():
            Clipboard.copy(key)
            note.text = "Copied. Paste it somewhere safe."

        def save():
            def into(folder):
                path = V.free_name(folder, "Srboli recovery key.txt")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(f"Srboli Vault recovery key\n\n{key}\n")
                note.text = f"Saved as {path}"
            pick_folder("Save the recovery key in", shared_storage_root(), into)

        pop = _popup("Your recovery key", [words, code, _row(_btn("Copy", copy),
                                                             _btn("Save to a file", save)), note,
                                           _btn("I have kept it", lambda: pop.dismiss(),
                                                primary=True)])
        pop.auto_dismiss = False
        pop.open()
        return pop

    # ── locked ──
    def _draw_locked(self):
        body = self.body
        body.add_widget(_text("The vault is locked."))
        self._warn_if_it_goes()
        password = _secret("Password", lambda: self.unlock(password.text))
        self.fields = [password]
        body.add_widget(password)
        body.add_widget(_btn("Unlock", lambda: self.unlock(password.text), 54, primary=True))
        ident = self._vault_id()
        if ident and bio.enabled(ident):
            body.add_widget(_btn("Unlock with fingerprint", self.unlock_finger, 54))
        elif bio.supported():
            body.add_widget(_text("For your fingerprint: unlock with the password once, then "
                                  "turn it on.", 12, color=(0.7, 0.75, 0.85, 1)))
        body.add_widget(self.status)
        body.add_widget(_btn("I forgot the password", self.ask_recovery, 40))
        body.add_widget(Widget())
        body.add_widget(self._folder_row())

    def _warn_if_it_goes(self):
        if goes_with_the_app(self.folder):
            self.body.add_widget(_text(
                "This vault is inside Srboli's own storage: removing Srboli removes it. "
                "Advanced, then Back up the vault.", 12, color=(0.95, 0.7, 0.45, 1)))

    def _vault_id(self):
        return read_json(os.path.join(self.folder, "vault.json"), {},
                         quarantine_bad=False).get("id", "")

    def _opened(self, vault):
        self.vault, self.shown = vault, PAGE
        self.draw()

    def unlock(self, password):
        folder = self.folder
        self.run("Unlocking...", lambda: V.Vault.unlock(folder, password), self._opened)

    def unlock_finger(self):
        folder, session = self.folder, self._session

        def got(master, error):
            if session != self._session:
                return
            if master is None:
                return self.say(error)
            self.run("Unlocking...", lambda: V.Vault.unlock_key(folder, master), self._opened)
        bio.unlock(self._vault_id(), got)

    def ask_recovery(self):
        key = TextInput(hint_text="Recovery key", multiline=False, size_hint_y=None, height=dp(44))
        first, second = _secret("New password"), _secret("New password again")
        note = _text("", 13, 36, color=(0.95, 0.85, 0.55, 1))

        def use():
            if first.text != second.text:
                note.text = "The two passwords differ."
                return
            folder, typed, password = self.folder, key.text, first.text

            def work():
                V.check_password(password)
                vault = V.Vault.unlock_recovery(folder, typed)
                vault.set_password(password)
                return vault
            pop.dismiss()
            self.run("Checking the recovery key...", work, self._opened)
        pop = _popup("Set a new password", [key, first, second, note,
                                            _btn("Unlock and change", use, primary=True),
                                            _btn("Cancel", lambda: pop.dismiss(), 40)])
        pop.open()
        return pop

    # ── open ──
    def _draw_open(self):
        body = self.body
        body.add_widget(_row(_btn("Add files", self.pick_add, primary=True),
                             _btn("Lock", self.lock), _btn("Advanced", self.advanced)))
        entries = self.vault.entries()
        total = sum(e["size"] for e in entries)
        self.status.text = self.message or (
            f"{len(entries)} file(s), {total / 1e6:.1f} MB" if entries
            else "Nothing here yet. Press Add files.")
        body.add_widget(self.status)
        if bio.supported() and not bio.enabled(self.vault.head["id"]):
            body.add_widget(_btn("Unlock with fingerprint next time", self.toggle_finger, 44))
        if self.vault.notice:
            body.add_widget(_text(self.vault.notice, 12, color=(0.95, 0.7, 0.45, 1)))
        lost = len(self.vault.unlisted())
        if lost and not self.busy:
            body.add_widget(_btn(f"Bring back {lost} file(s) missing from the list",
                                 self.recover, 44))
        self._warn_if_it_goes()
        scroll = ScrollView(do_scroll_x=False)
        grid = GridLayout(size_hint_y=None, spacing=dp(6), cols=3)
        grid.bind(minimum_height=grid.setter("height"),
                  width=lambda w, v: setattr(w, "cols", max(2, int((v + dp(6)) // (TILE + dp(6))))))
        waiting = []
        for entry in entries[:self.shown]:
            tile = Tile(entry)
            tile.bind(on_release=lambda w: self.open_entry(w.entry["id"]))
            grid.add_widget(tile)
            if entry["picture"] or is_video(entry["name"]):
                waiting.append(tile)
        scroll.add_widget(grid)
        body.add_widget(scroll)
        if len(entries) > self.shown:
            body.add_widget(_btn(f"Show more ({len(entries) - self.shown} left)", self.more, 40))
        if waiting:
            vault = self.vault

            def some(dt):                       # a few per frame: the screen stays usable
                for tile in waiting[:4]:
                    try:
                        data = vault.thumb(tile.entry["id"])
                        if data:
                            tile.show_picture(data)
                    except Exception:
                        tile.picture.text = "damaged"
                del waiting[:4]
                return bool(waiting)
            self._thumbs = Clock.schedule_interval(some, 0)

    def recover(self):
        vault = self.vault

        def done(count):
            vault.notice = ""
            self.draw()
            self.say(f"Brought back {count} file(s). Their old names are lost."
                     if count else "Those files are too damaged to open.")
        self.run("Looking...", vault.recover, done)

    def _stop_thumbs(self):
        if getattr(self, "_thumbs", None):
            self._thumbs.cancel()
            self._thumbs = None

    def more(self):
        self.shown += PAGE
        self.draw()

    def pick_add(self):
        pick_files("Add to the vault", "Add to the vault", self.add_paths)

    def add_paths(self, paths):
        vault = self.vault
        if vault is None:
            return

        def work():
            added, failed = [], []
            for i, path in enumerate(paths, 1):
                Clock.schedule_once(lambda dt, i=i: self.busy and self.say(
                    f"Encrypting {i} of {len(paths)}..."))
                try:
                    vault.add(path)
                    added.append(path)
                except Exception as e:
                    failed.append(f"{os.path.basename(path)}: {e}")
            return added, failed

        def done(result):
            added, failed = result
            self.draw()
            if failed:
                self.say(f"Could not add {len(failed)}. {failed[0]}")
            if added:
                self.ask_delete(added)
        self.run("Encrypting...", work, done)

    def ask_delete(self, paths):
        words = _text(f"{len(paths)} file(s) are now in the vault. The originals are still "
                      "where they were, readable by anyone. Delete them for good?\n\n"
                      "Copies in cloud backups or a trash are not touched by this.")

        def delete():
            pop.dismiss()
            left = 0
            for path in paths:
                try:
                    os.remove(path)
                    bio.forget_media(path)
                except OSError:
                    left += 1
            self.say(f"{left} original(s) could not be deleted." if left
                     else "Originals deleted.")
        pop = _popup("Delete the originals?",
                     [words, _row(_btn("Keep them", lambda: pop.dismiss()),
                                  _btn("Delete originals", delete,
                                       background_color=(0.7, 0.25, 0.25, 1)))])
        pop.open()
        return pop

    def open_entry(self, fid):
        entry, vault = self.vault.entry(fid), self.vault
        video = is_video(entry["name"])

        def show(picture):
            box = BoxLayout(orientation="vertical", spacing=dp(6))
            pop = Popup(title=entry["name"], content=box, size_hint=(0.96, 0.96))
            if picture:
                box.add_widget(Image(texture=CoreImage(io.BytesIO(picture), ext="jpg",
                                                       nocache=True).texture, fit_mode="contain"))
            else:
                box.add_widget(_text(f"{entry['size'] / 1e6:.2f} MB. "
                                     + ("Press Play." if video else "Export it to open it."),
                                     halign="center"))
                box.add_widget(Widget())
            if video:
                box.add_widget(_btn("Play", lambda: (pop.dismiss(), self.play(fid)), 54,
                                    primary=True))
            box.add_widget(_row(_btn("Export", lambda: (pop.dismiss(), self.export(fid)),
                                     primary=not video),
                                _btn("Delete", lambda: (pop.dismiss(), self.ask_remove(fid))),
                                _btn("Close", pop.dismiss)))
            pop.open()
        if entry["picture"]:
            self.run("Opening...", lambda: V.make_picture(vault.read(fid), 2048), show)
        elif video:
            self.run("Opening...", lambda: vault.thumb(fid), show)
        else:
            show(None)

    # ── watching a video ──
    def play(self, fid):
        vault, session = self.vault, self._session

        def work():
            path = vault.play_copy(fid)
            if session != self._session:        # locked meanwhile
                V.clear_played()
            elif vault.thumb(fid) is None:      # added before videos had pictures
                frame = V.video_picture(path)
                if frame:
                    vault.set_thumb(fid, frame)
            return path
        self.run("Opening the video...", work, self._watch)

    def _watch(self, path):
        self.draw()
        if bio.ON_ANDROID:
            try:
                from screens.video_player_screen import _play_native
                self.playing_outside = True
                _play_native([path], 0, private=True)
            except Exception as e:
                self.playing_outside = False
                V.clear_played()
                self.say(f"Could not start the player: {e}")
            return
        try:
            from screens.ffvideo import Video
            video = Video(path, state="play", fit_mode="contain")
        except Exception as e:
            V.clear_played()
            return self.say(f"Could not play it here ({e}). Export it to watch it.")
        seek = Slider(min=0, max=1, size_hint_y=None, height=dp(36))

        def toggle():
            video.state = "pause" if video.state == "play" else "play"

        def tick(dt):
            button.text = "Pause" if video.state == "play" else "Play"
            if video.duration and not held:
                seek.value = max(0.0, min(1.0, video.position / video.duration))

        held = []

        def pressed(slider, touch):
            if slider.collide_point(*touch.pos):
                held.append(touch.uid)

        def released(slider, touch):
            if touch.uid in held:
                held.remove(touch.uid)
                video.seek(slider.value)
        seek.bind(on_touch_down=pressed, on_touch_up=released)
        button = _btn("Pause", toggle, primary=True)
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        pop = Popup(title=os.path.basename(path), content=box, size_hint=(0.96, 0.96))
        for w in (video, seek, _row(button, _btn("Close", pop.dismiss))):
            box.add_widget(w)
        ticker = Clock.schedule_interval(tick, 0.25)

        def closed(*a):
            ticker.cancel()
            video.unload()
            V.clear_played()
        pop.bind(on_dismiss=closed)
        pop.open()
        return pop

    def export(self, fid):
        vault = self.vault

        def into(folder):
            self.run("Exporting...", lambda: vault.export(fid, folder), saved)

        def saved(path):
            bio.scan_media(path)
            self.say(f"Saved as {path}")
        pick_folder("Export (decrypted) to", shared_storage_root(), into)

    def ask_remove(self, fid):
        def remove():
            pop.dismiss()
            self.vault.remove(fid)
            self.draw()
        name = self.vault.entry(fid)["name"]
        pop = _popup("Delete from the vault?",
                     [_text(f"{name} will be gone for good, unless you have it elsewhere."),
                      _row(_btn("Cancel", lambda: pop.dismiss()),
                           _btn("Delete", remove, background_color=(0.7, 0.25, 0.25, 1)))])
        pop.open()
        return pop

    # ── advanced ──
    def advanced(self):
        ident = self.vault.head["id"]
        buttons = [_btn("Change password", lambda: (pop.dismiss(), self.ask_password())),
                   _btn("New recovery key", lambda: (pop.dismiss(), self.new_recovery()))]
        why = bio.problem()
        if why:
            buttons.append(_text(f"Fingerprint unlock is not available: {why}", 12))
        if bio.supported():
            on = bio.enabled(ident)
            buttons.append(_btn(f"Fingerprint unlock: {'on' if on else 'off'}",
                                lambda: (pop.dismiss(), self.toggle_finger())))
        buttons += [_btn("Back up the vault", lambda: (pop.dismiss(), self.backup())),
                    _btn("Export everything", lambda: (pop.dismiss(), self.export_all())),
                    _text(f"Vault folder: {self.folder}", 12),
                    _btn("Close", lambda: pop.dismiss(), 40)]
        pop = _popup("Advanced", buttons)
        pop.open()
        return pop

    def ask_password(self):
        first, second = _secret("New password"), _secret("New password again")
        note = _text("", 13, 30, color=(0.95, 0.85, 0.55, 1))
        vault = self.vault

        def change():
            if first.text != second.text:
                note.text = "The two passwords differ."
                return
            password = first.text
            pop.dismiss()
            self.run("Changing...", lambda: vault.set_password(password),
                     lambda r: self.say("Password changed."))
        pop = _popup("Change password", [first, second, note, _btn("Change", change, primary=True),
                                         _btn("Cancel", lambda: pop.dismiss(), 40)])
        pop.open()
        return pop

    def new_recovery(self):
        self.run("Making a new key...", self.vault.renew_recovery_key, self.show_recovery)

    def toggle_finger(self):
        ident = self.vault.head["id"]
        if bio.enabled(ident):
            bio.disable(ident)
            return self.say("Fingerprint unlock is off.")

        def got(ok, error):
            self.say("Fingerprint unlock is on." if ok else error)
            if ok and self.vault is not None:
                self.draw()                     # the "turn it on" button goes away
        bio.enable(ident, self.vault.master, got)

    def backup(self):
        vault = self.vault
        pick_folder("Put a copy of the vault in", shared_storage_root(), lambda folder: self.run(
            "Backing up...", lambda: vault.backup(folder),
            lambda path: self.say(f"Backup (still encrypted): {path}")))

    def export_all(self):
        vault = self.vault

        def into(folder):
            def work():
                for entry in vault.entries():
                    bio.scan_media(vault.export(entry["id"], folder))
            self.run("Exporting everything...", work,
                     lambda r: self.say(f"All files are decrypted in {folder}"))
        pick_folder("Export everything (decrypted) to", shared_storage_root(), into)

    # ── one file ──
    def _draw_single(self):
        body = self.body
        body.add_widget(_text("Lock a single file with a password, to send or store it. You get "
                              f"a {V.EXT} copy; the original stays. Whoever opens it needs "
                              "Srboli and the password. There is no recovery key for these."))
        body.add_widget(_btn("Lock a file", lambda: pick_files(
            "Lock which file?", "Lock this file",
            lambda p: self.ask_file_password(p[0], True), multi=False), 54, primary=True))
        body.add_widget(_btn("Open a locked file", lambda: pick_files(
            "Open which file?", "Open this file", lambda p: self.ask_file_password(p[0], False),
            filters=["*" + V.EXT], multi=False), 54))
        body.add_widget(self.status)
        body.add_widget(Widget())

    def ask_file_password(self, path, locking):
        first = _secret("Password")
        second = _secret("The same password again") if locking else None
        note = _text("", 13, 30, color=(0.95, 0.85, 0.55, 1))

        def go():
            if locking and first.text != second.text:
                note.text = "The two passwords differ."
                return
            password = first.text
            fn = V.encrypt_file if locking else V.decrypt_file
            pop.dismiss()
            self.run("Working...", lambda: fn(path, password),
                     lambda out: (bio.scan_media(out), self.say(f"Saved as {out}")))
        pop = _popup(os.path.basename(path),
                     [first] + ([second] if locking else []) +
                     [note, _btn("Lock it" if locking else "Open it", go, primary=True),
                      _btn("Cancel", lambda: pop.dismiss(), 40)])
        pop.open()
        return pop
