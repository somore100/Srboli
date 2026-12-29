# screens/music_screen.py
# Music Player — custom playlists saved as JSON, folder-to-playlist import,
# volume, pause, seek, autonext. Linux + Windows compatible.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import sys
import json
from core.jsonio import read_json, write_json_atomic
import subprocess

from kivy.uix.screenmanager import Screen
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.scrollview import ScrollView
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.popup import Popup
from kivy.clock import Clock
from kivy.metrics import dp, sp

from core.seekbar import SeekBar
from core.android_player import AndroidPlayer
from core.sliders import typable
from core import audio_length, music_speed
from core import mini_player

try:
    import pygame
    pygame.mixer.init()
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

AUDIO_EXTS     = (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac")
REPEAT_ORDER = ("all", "one", "off")
REPEAT_TEXT = {"all": "Repeat: All", "one": "Repeat: One", "off": "Repeat: Off"}


def next_index(mode, index, count):
    """Which track follows when `index` ends, or None to stop."""
    if not count or index is None:
        return None
    if mode == "one":
        return index
    if mode == "off":
        return index + 1 if index + 1 < count else None
    return (index + 1) % count


def _playlists_dir():
    # Android: "~" isn't writable (PermissionError at import time), so use
    # the app's own data folder there. Desktop keeps the old location so
    # existing playlists are still found.
    try:
        from kivy.utils import platform as _plat
        if _plat == "android":
            import app_data
            return app_data.subdir("playlists")
    except Exception:
        pass
    path = os.path.join(os.path.expanduser("~"), ".srboli_playlists")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        import tempfile
        path = tempfile.mkdtemp(prefix="srboli_playlists_")
    return path


PLAYLISTS_DIR  = _playlists_dir()


def _home():
    try:
        from core.android_storage import shared_storage_root
        return shared_storage_root()
    except Exception:
        return os.path.expanduser("~")


def _open_external(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception:
        return False


def _save_playlist(name, tracks):
    path = os.path.join(PLAYLISTS_DIR, f"{name}.json")
    write_json_atomic(path, {"name": name, "tracks": tracks})


def _load_playlist(name):
    path = os.path.join(PLAYLISTS_DIR, f"{name}.json")
    data = read_json(path, None)
    if data is None:
        raise OSError(f"playlist {name!r} is missing or unreadable")
    return data


def _list_playlists():
    return [f[:-5] for f in os.listdir(PLAYLISTS_DIR) if f.endswith(".json")]


class MusicScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)

        # playback state
        self.playlist      = []     # current track list
        self.current_index = None
        self.playing       = False
        self.paused        = False
        self.repeat        = "all"  # "all" loops the list, "one" repeats a track, "off" stops at the end
        self._current_start_pos = 0.0    # where this stretch began, in the song's own time
        self.speed = 1.0
        self._source = None              # the file pygame has loaded (a copy unless 1x)
        self._durations    = {}
        self._update_ev    = None
        self._current_playlist_name = None
        # Android has no pygame: the playlist plays in PlayerService (Java), which
        # also shows the media notification and lock-screen controls.
        self._ap = AndroidPlayer()
        self._android = (not HAS_PYGAME) and self._ap.available
        self._android_seen = False

        root = BoxLayout(orientation="vertical", padding=6, spacing=5)

        # ── tabs ──────────────────────────────────────────────────────────
        self.tabs = TabbedPanel(do_default_tab=False, tab_height=dp(40))
        self.tabs.add_widget(self._build_player_tab())
        self.tabs.add_widget(self._build_playlists_tab())
        root.add_widget(self.tabs)

        back = Button(text="< Back", size_hint_y=None, height=dp(44))
        back.bind(on_release=lambda *a: setattr(self.manager, "current", "dashboard"))
        root.add_widget(back)

        self.add_widget(root)

    # ═══════════════════════════════════════════════════════════════════════
    # PLAYER TAB
    # ═══════════════════════════════════════════════════════════════════════
    def _build_player_tab(self):
        tab = TabbedPanelItem(text="> Player")
        layout = BoxLayout(orientation="vertical", spacing=5, padding=5)

        # ── now playing ──
        self.track_label = Label(
            text="— no track —", size_hint_y=None, height=dp(26),
            font_size=sp(13), shorten=True, shorten_from="left")
        layout.add_widget(self.track_label)

        # ── playlist name badge ──
        self._pl_badge = Label(
            text="", size_hint_y=None, height=dp(20),
            font_size=sp(11), color=(0.5, 0.8, 1, 1))
        layout.add_widget(self._pl_badge)

        # ── timeline: tap or drag anywhere on the bar; seeks on release ──
        self.timeline = SeekBar()
        self.timeline.bind(on_scrub=self._on_scrub, on_seek=self._on_seek)
        layout.add_widget(self.timeline)
        time_row = BoxLayout(size_hint_y=None, height=dp(20))
        self.time_label = Label(text="0:00", font_size=sp(12), halign="left")
        self.dur_label = Label(text="0:00", font_size=sp(12), halign="right")
        for lbl in (self.time_label, self.dur_label):
            lbl.bind(size=lbl.setter("text_size"))
            time_row.add_widget(lbl)
        layout.add_widget(time_row)

        # ── volume ──
        vol_row = BoxLayout(size_hint_y=None, height=dp(36), spacing=6)
        vol_row.add_widget(Label(text="Volume", size_hint_x=None,
                                 width=dp(56), font_size=sp(12)))
        self.vol_slider = SeekBar(height=dp(36), show_ticks=False)
        from core import music_prefs
        self.vol_slider.value = music_prefs.load_volume()
        self.vol_slider.bind(on_scrub=self._set_volume, on_seek=self._set_volume)
        vol_row.add_widget(self.vol_slider)
        self.vol_label = Label(text=f"{int(round(self.vol_slider.value * 100))}%", size_hint_x=None, width=dp(44),
                               font_size=sp(12))
        typable(self.vol_label, self.vol_slider, "Volume (%)", scale=100,
                after=lambda v: self._set_volume(self.vol_slider, v))
        vol_row.add_widget(self.vol_label)
        self.speed_btn = Button(text=music_speed.label(self.speed), size_hint_x=None,
                                width=dp(52), font_size=sp(12))
        self.speed_btn.bind(on_release=lambda *a: self.cycle_speed())
        vol_row.add_widget(self.speed_btn)
        layout.add_widget(vol_row)

        # ── track list ──
        sv = ScrollView(size_hint=(1, 0.40))
        self._track_grid = GridLayout(cols=1, spacing=2, size_hint_y=None)
        self._track_grid.bind(minimum_height=self._track_grid.setter("height"))
        sv.add_widget(self._track_grid)
        layout.add_widget(sv)

        # ── load row ──
        load_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=5)
        add_files_btn  = Button(text="+ Files",   font_size=sp(12))
        add_folder_btn = Button(text=" Folder",  font_size=sp(12))
        clear_btn      = Button(text="Del Clear",   font_size=sp(12),
                                size_hint_x=None, width=dp(80))
        add_files_btn.bind(on_release=self._load_files)
        add_folder_btn.bind(on_release=self._load_folder)
        clear_btn.bind(on_release=self._clear_playlist)
        load_row.add_widget(add_files_btn)
        load_row.add_widget(add_folder_btn)
        load_row.add_widget(clear_btn)
        layout.add_widget(load_row)

        # ── controls ──
        ctrl = BoxLayout(size_hint_y=None, height=dp(48), spacing=4)
        btns = [
            ("<<", self._prev_track),
            ("Play",  self._play_current),
            ("Pause", self._toggle_pause),
            ("Stop",  self._stop),
            (">>", self._next_track),
            ("-10s", lambda *a: self._seek_relative(-10)),
            ("+10s", lambda *a: self._seek_relative(10)),
        ]
        for txt, cb in btns:
            b = Button(text=txt, font_size=sp(12))
            b.bind(on_release=cb)
            ctrl.add_widget(b)
        self.repeat_btn = Button(text=REPEAT_TEXT[self.repeat], font_size=sp(11),
                                 size_hint_x=None, width=dp(96))
        self.repeat_btn.bind(on_release=self._cycle_repeat)
        ctrl.add_widget(self.repeat_btn)
        layout.add_widget(ctrl)

        tab.add_widget(layout)
        return tab

    # ═══════════════════════════════════════════════════════════════════════
    # PLAYLISTS TAB
    # ═══════════════════════════════════════════════════════════════════════
    def _build_playlists_tab(self):
        tab = TabbedPanelItem(text="Copy Playlists")
        layout = BoxLayout(orientation="vertical", spacing=6, padding=8)

        # save current as playlist
        save_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=6)
        save_row.add_widget(Label(text="Save current as:",
                                  size_hint_x=None, width=dp(130), font_size=sp(13)))
        self._pl_name_input = TextInput(
            hint_text="Playlist name", multiline=False, font_size=sp(13))
        save_btn = Button(text="Save", size_hint_x=None, width=dp(80),
                          font_size=sp(13))
        save_btn.bind(on_release=self._save_current_playlist)
        save_row.add_widget(self._pl_name_input)
        save_row.add_widget(save_btn)
        layout.add_widget(save_row)

        # saved playlists list
        layout.add_widget(Label(text="Saved playlists:",
                                size_hint_y=None, height=dp(24), font_size=sp(13)))
        sv = ScrollView()
        self._pl_grid = GridLayout(cols=1, spacing=4, size_hint_y=None)
        self._pl_grid.bind(minimum_height=self._pl_grid.setter("height"))
        sv.add_widget(self._pl_grid)
        layout.add_widget(sv)

        refresh_btn = Button(text=" Refresh list", size_hint_y=None,
                             height=dp(38), font_size=sp(13))
        refresh_btn.bind(on_release=lambda *a: self._refresh_playlists_ui())
        layout.add_widget(refresh_btn)

        tab.add_widget(layout)
        self._refresh_playlists_ui()
        return tab

    # ═══════════════════════════════════════════════════════════════════════
    # PLAYLIST MANAGEMENT
    # ═══════════════════════════════════════════════════════════════════════
    def _save_current_playlist(self, *a):
        name = self._pl_name_input.text.strip()
        if not name:
            self._popup("Error", "Enter a playlist name first.")
            return
        if not self.playlist:
            self._popup("Error", "No tracks loaded to save.")
            return
        # sanitise filename
        safe = "".join(c if c.isalnum() or c in " _-" else "_" for c in name)
        try:
            _save_playlist(safe, self.playlist)
            self._current_playlist_name = safe
            self._pl_badge.text = f"Playlist: {safe}"
            self._pl_name_input.text = ""
            self._refresh_playlists_ui()
            self._popup("Saved", f"Playlist '{safe}' saved.")
        except Exception as e:
            self._popup("Error", str(e))

    def _refresh_playlists_ui(self):
        if not hasattr(self, "_pl_grid"):
            return
        self._pl_grid.clear_widgets()
        for pl_name in sorted(_list_playlists()):
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=5)
            lbl = Button(text=pl_name, font_size=sp(13), halign="left")
            lbl.bind(on_release=lambda inst, n=pl_name: self._load_saved_playlist(n))
            del_btn = Button(text="x", size_hint_x=None, width=dp(36),
                             font_size=sp(13))
            del_btn.bind(on_release=lambda inst, n=pl_name: self._delete_playlist(n))
            row.add_widget(lbl)
            row.add_widget(del_btn)
            self._pl_grid.add_widget(row)

    def _load_saved_playlist(self, name):
        try:
            data = _load_playlist(name)
            tracks = [t for t in data["tracks"] if os.path.exists(t)]
            if not tracks:
                self._popup("Empty", "No valid tracks found in this playlist.")
                return
            self.playlist = tracks
            self.current_index = 0
            self._current_playlist_name = name
            self._pl_badge.text = f"Playlist: {name}"
            self._refresh_track_ui()
            self.tabs.switch_to(self.tabs.tab_list[-1])  # go to player tab
            self._play_current()
        except Exception as e:
            self._popup("Error", str(e))

    def _delete_playlist(self, name):
        path = os.path.join(PLAYLISTS_DIR, f"{name}.json")
        try:
            os.remove(path)
            self._refresh_playlists_ui()
        except Exception as e:
            self._popup("Error", str(e))

    # ═══════════════════════════════════════════════════════════════════════
    # LOADING TRACKS
    # ═══════════════════════════════════════════════════════════════════════
    def _load_files(self, *a):
        chooser = FileChooserIconView(path=_home(), multiselect=True)
        add_btn = Button(text="Add selected", size_hint_y=None, height=dp(44))
        layout  = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(add_btn)
        popup = Popup(title="Select audio files", content=layout,
                      size_hint=(0.92, 0.92))

        def _add(inst):
            added = 0
            for p in chooser.selection:
                if os.path.isfile(p) and p.lower().endswith(AUDIO_EXTS):
                    if p not in self.playlist:
                        self.playlist.append(p)
                        added += 1
            if added:
                self._refresh_track_ui()
            popup.dismiss()

        add_btn.bind(on_release=_add)
        popup.open()

    def _load_folder(self, *a):
        chooser = FileChooserIconView(path=_home(), dirselect=True,
                                      multiselect=False)
        btn = Button(text="Load folder", size_hint_y=None, height=dp(44))
        layout = BoxLayout(orientation="vertical")
        layout.add_widget(chooser)
        layout.add_widget(btn)
        popup = Popup(title="Select folder", content=layout,
                      size_hint=(0.92, 0.92))

        def _load(inst):
            folder = chooser.path
            if chooser.selection and os.path.isdir(chooser.selection[0]):
                folder = chooser.selection[0]
            added = 0
            for fn in sorted(os.listdir(folder)):
                if fn.lower().endswith(AUDIO_EXTS):
                    p = os.path.join(folder, fn)
                    if p not in self.playlist:
                        self.playlist.append(p)
                        added += 1
            if added:
                self._refresh_track_ui()
            popup.dismiss()

        btn.bind(on_release=_load)
        popup.open()

    def play(self, path, *more):
        """Play files handed over by 'Open with': added to the playlist, the first played."""
        files = [x for x in (path,) + more if os.path.isfile(x)]
        if not files:
            return
        for x in files:
            if x not in self.playlist:
                self.playlist.append(x)
        self._refresh_track_ui()
        self._select_and_play(self.playlist.index(files[0]))

    def _clear_playlist(self, *a):
        self._stop()
        self.playlist = []
        self.current_index = None
        self._current_playlist_name = None
        self._pl_badge.text = ""
        self._refresh_track_ui()

    def _refresh_track_ui(self):
        self._track_grid.clear_widgets()
        for idx, p in enumerate(self.playlist):
            row = BoxLayout(size_hint_y=None, height=dp(34), spacing=3)
            name = os.path.basename(p)
            # highlight current
            color = (0.2, 0.6, 1, 1) if idx == self.current_index else (1,1,1,1)
            btn = Button(text=name, font_size=sp(11), color=color, halign="left")
            btn.bind(on_release=lambda inst, i=idx: self._select_and_play(i))
            rm = Button(text="x", size_hint_x=None, width=dp(30), font_size=sp(11))
            rm.bind(on_release=lambda inst, i=idx: self._remove_track(i))
            row.add_widget(btn)
            row.add_widget(rm)
            self._track_grid.add_widget(row)

    def _remove_track(self, idx):
        if 0 <= idx < len(self.playlist):
            if self.current_index == idx:
                self._stop()
                self.current_index = None
            elif self.current_index and self.current_index > idx:
                self.current_index -= 1
            del self.playlist[idx]
            self._refresh_track_ui()

    def _select_and_play(self, idx):
        self.current_index = idx
        self._play_current()

    # ═══════════════════════════════════════════════════════════════════════
    # PLAYBACK
    # ═══════════════════════════════════════════════════════════════════════
    def _play_current(self, *a):
        mini_player.close_open()          # it uses the same channel
        if not self.playlist:
            return
        if self.current_index is None:
            self.current_index = 0
        track = self.playlist[self.current_index]
        self.track_label.text = f"Loading: {os.path.basename(track)}"
        self.paused = False

        if self._android:
            if self._ap.play(self.playlist, self.current_index, self.repeat,
                             self.vol_slider.value):
                self._ap.set_speed(self.speed)
                self.playing = True
                self._android_seen = False
                self.track_label.text = os.path.basename(track)
                self.timeline.value = 0.0
                self._refresh_track_ui()
                self._restart_update()
            else:
                self.track_label.text = "Could not start the Android player"
            return

        if HAS_PYGAME:
            # Load in background thread to avoid UI freeze
            def _load():
                try:
                    speed = self.speed
                    try:
                        source = music_speed.render(track, speed)
                    except RuntimeError as e:
                        source, speed = track, 1.0
                        Clock.schedule_once(lambda dt, why=str(e): self._no_speed(why), 0.3)
                    pygame.mixer.music.load(source)
                    self._source = source
                    dur = self._get_duration(track)
                    def _on_main(dt):
                        try:
                            pygame.mixer.music.play()
                            pygame.mixer.music.set_volume(self.vol_slider.value)
                            self._current_start_pos = 0.0
                            self.playing = True
                            self.track_label.text = os.path.basename(track)
                            self.timeline.max = dur if dur and dur > 0 else 1.0
                            self.timeline.value = 0.0
                            self.dur_label.text = self._fmt(self.timeline.max)
                            self._refresh_track_ui()
                            self._restart_update()
                        except Exception as e:
                            self.track_label.text = f"Error: {e}"
                    Clock.schedule_once(_on_main, 0)
                except Exception as e:
                    def _err(dt):
                        self.track_label.text = f"Load error: {e}"
                        _open_external(track)
                        self.playing = True
                    Clock.schedule_once(_err, 0)

            import threading as _th
            _th.Thread(target=_load, daemon=True).start()
            return

        # fallback — no player at all
        _open_external(track)
        self.playing = True

    def _toggle_pause(self, *a):
        if self._android:
            if self.playing and self._ap.toggle():
                self.paused = not self.paused
            elif not self.playing and self.playlist:
                self._play_current()
            return
        if not HAS_PYGAME or not self.playing:
            return
        if self.paused:
            pygame.mixer.music.unpause()
            self.paused = False
            self._restart_update()
        else:
            pygame.mixer.music.pause()
            self.paused = True
            if self._update_ev:
                self._update_ev.cancel()

    def _stop(self, *a):
        if self._android:
            self._ap.stop()
        if HAS_PYGAME:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
        self.playing = False
        self.paused  = False
        if self._update_ev:
            self._update_ev.cancel()
            self._update_ev = None
        self.time_label.text = "Stopped"

    def _set_volume(self, slider, val):
        self.vol_label.text = f"{int(round(val * 100))}%"
        from core import music_prefs
        music_prefs.save_volume(val)
        if self._android:
            self._ap.set_volume(val)
        if HAS_PYGAME:
            try:
                pygame.mixer.music.set_volume(val)
            except Exception:
                pass

    def _restart_update(self):
        if self._update_ev:
            self._update_ev.cancel()
        self._update_ev = Clock.schedule_interval(self._tick, 0.5)

    def _tick(self, dt):
        if self._android:
            return self._android_tick()
        if not HAS_PYGAME:
            return
        try:
            busy = pygame.mixer.music.get_busy()
        except Exception:
            busy = False

        if self.playing and not busy and not self.paused:
            nxt = next_index(self.repeat, self.current_index, len(self.playlist))
            if nxt is None:
                self._stop()
            else:
                self.current_index = nxt
                self._play_current()
            return

        try:
            absolute = self._position()
            if not self.timeline.scrubbing:      # don't fight the finger
                self.timeline.value = min(absolute, self.timeline.max)
                self.time_label.text = self._fmt(absolute)
            self.dur_label.text = self._fmt(self.timeline.max)
        except Exception:
            pass

    def _android_tick(self):
        """Mirror PlayerService (which plays and moves to the next track itself)."""
        st = self._ap.state()
        if st is None:
            return
        if not st["playing"]:
            if self._android_seen or st["ended"] or st["error"]:
                # stopped from the notification, the list ran out, or a file failed
                self._android_seen = False
                self.playing = self.paused = False
                if self._update_ev:
                    self._update_ev.cancel()
                    self._update_ev = None
                self.time_label.text = "Stopped"
                if st["error"]:
                    self.track_label.text = st["error"][:120]
            return
        self._android_seen = True
        self.paused = st["paused"]
        if 0 <= st["index"] < len(self.playlist) and st["index"] != self.current_index:
            self.current_index = st["index"]
            self.track_label.text = os.path.basename(self.playlist[self.current_index])
            self._refresh_track_ui()
        if st["dur"] > 0:
            self.timeline.max = st["dur"]
            self.dur_label.text = self._fmt(st["dur"])
        if not self.timeline.scrubbing:
            self.timeline.value = min(st["pos"], self.timeline.max)
            self.time_label.text = self._fmt(st["pos"])

    def on_enter(self, *a):
        """Back on the screen: show what the Android service is playing."""
        if self._android and self._ap.state() and self._ap.state()["playing"] and self.playlist:
            self.playing = True
            self._restart_update()

    def _on_scrub(self, bar, value):
        self.time_label.text = self._fmt(value)

    def _on_seek(self, bar, value):
        self._seek_to(value)

    def _seek_relative(self, seconds):
        if self._android:
            st = self._ap.state()
            if st and st["playing"]:
                self._ap.seek(st["pos"] + seconds)
            return
        self._seek_to(self._position() + seconds)

    def _seek_to(self, position):
        if self._android:
            if self.playing:
                self._ap.seek(max(0.0, position))
            return
        if not self.playlist or self.current_index is None or not HAS_PYGAME:
            return
        position = max(0.0, min(position, self.timeline.max - 0.01))
        track = self.playlist[self.current_index]
        try:
            pygame.mixer.music.stop()
            source = music_speed.render(track, self.speed)
            pygame.mixer.music.load(source)
            self._source = source
            pygame.mixer.music.play(start=position / self.speed)
            pygame.mixer.music.set_volume(self.vol_slider.value)
            self._current_start_pos = position
            self.playing = True
            self.paused = False
            self._restart_update()
        except Exception:
            pass

    def _position(self):
        """Where we are in the song, in its own seconds whatever the speed."""
        try:
            pos_ms = pygame.mixer.music.get_pos()
        except Exception:
            pos_ms = 0
        return self._current_start_pos + max(0, pos_ms) / 1000.0 * self.speed

    def _no_speed(self, why):
        self.speed = 1.0
        self.speed_btn.text = music_speed.label(self.speed)
        self._popup("Speed", why)

    def cycle_speed(self):
        new = music_speed.following(self.speed)
        if self._android:
            self.speed = new
            self.speed_btn.text = music_speed.label(new)
            self._ap.set_speed(new)
            return
        if not (HAS_PYGAME and self.playing and self.current_index is not None):
            self.speed = new
            self.speed_btn.text = music_speed.label(new)
            return
        track = self.playlist[self.current_index]
        self.speed_btn.text = "..."
        self.speed_btn.disabled = True

        def work():
            try:
                music_speed.render(track, new)
                error = None
            except RuntimeError as e:
                error = str(e)
            Clock.schedule_once(lambda dt: self._speed_ready(track, new, error), 0)

        import threading as _th
        _th.Thread(target=work, daemon=True).start()

    def _speed_ready(self, track, new, error):
        self.speed_btn.disabled = False
        if error:
            self.speed_btn.text = music_speed.label(self.speed)
            self._popup("Speed", error)
            return
        where, paused = self._position(), self.paused      # measured at the old speed
        self.speed = new
        self.speed_btn.text = music_speed.label(new)
        if (self.playing and self.current_index is not None
                and self.playlist[self.current_index] == track):
            self._seek_to(where)
            if paused:
                self._toggle_pause()

    def _prev_track(self, *a):
        if not self.playlist:
            return
        self.current_index = ((self.current_index or 0) - 1) % len(self.playlist)
        self._play_current()

    def _next_track(self, *a):
        if not self.playlist:
            return
        self.current_index = ((self.current_index or 0) + 1) % len(self.playlist)
        self._play_current()

    def _cycle_repeat(self, *a):
        self.repeat = REPEAT_ORDER[(REPEAT_ORDER.index(self.repeat) + 1)
                                   % len(REPEAT_ORDER)]
        self.repeat_btn.text = REPEAT_TEXT[self.repeat]
        if self._android:
            self._ap.set_repeat(self.repeat)

    def _get_duration(self, path):
        if path in self._durations:
            return self._durations[path]
        try:
            dur = audio_length.length(path)
            if not dur and os.path.getsize(path) < 10_000_000:
                dur = pygame.mixer.Sound(path).get_length()     # decoding this one is cheap
            self._durations[path] = dur
            return dur or None
        except Exception:
            return None

    @staticmethod
    def _fmt(seconds):
        try:
            s = int(seconds or 0)
            return f"{s // 60}:{s % 60:02d}"
        except Exception:
            return "0:00"

    def _popup(self, title, msg):
        Popup(title=title, content=Label(text=msg),
              size_hint=(0.72, 0.38)).open()
