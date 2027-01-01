# screens/media_viewer_screen.py - "Media Player": pictures, videos and sounds in one list,
# one after another. The Image Viewer, Video Player and Music Player stay for the work
# that is their own; this one is for a bunch of different files that belong together.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import platform

from core import media_view_core as core
from core import mini_player, music_prefs, sliders, theme
from screens.image_viewer_screen import _Area, read_picture, texture_of
from core import svg_core
from screens.scaffold import ToolScreen

ANDROID = platform == "android"
NOTHING = "Add pictures, videos and sounds, or share several to Srboli."


class MediaViewerScreen(ToolScreen):
    title = "Media Player"

    def __init__(self, **kw):
        super().__init__(**kw)
        svg_core.prepare()
        self.files, self.index, self._ticket = [], -1, 0
        self.sound = self.video = self._tick_ev = None
        self._paused_at, self._seeking = 0, False

        self.info = Label(text=NOTHING, size_hint_y=None, height=dp(22), font_size=sp(12),
                          color=theme.MUTED, shorten=True, shorten_from="center",
                          halign="center", valign="middle")
        self.info.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.info)
        self.stage = BoxLayout()
        self.area = _Area(self.step)                      # pictures: zoom and swipe
        self.caption = Label(text="", font_size=sp(15), halign="center", valign="middle")
        self.caption.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(24), v[1])))
        self.body.add_widget(self.stage)

        self.bar = BoxLayout(size_hint_y=None, height=0, spacing=dp(6))
        self.time = Label(text="", size_hint_x=None, width=dp(96), font_size=sp(12))
        self.seek = Slider(min=0, max=1, value=0)
        self.seek.bubble = lambda share: sliders.clock(share * self._length())
        self.seek.bind(on_touch_down=self._seek_down, on_touch_up=self._seek_up)
        self.bar.add_widget(self.time)
        self.bar.add_widget(self.seek)
        self.body.add_widget(self.bar)

        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))
        self.prev_btn = self._button(row, "<", lambda: self.step(-1), size_hint_x=0.5)
        self.play_btn = self._button(row, "Play", self.toggle)
        self.next_btn = self._button(row, ">", lambda: self.step(1), size_hint_x=0.5)
        self.body.add_widget(row)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self._button(row, "Add files", self.choose, background_color=(0.2, 0.55, 0.2, 1))
        self.auto = ToggleButton(text="Play next: on", state="down", font_size=sp(13))
        self.auto.bind(state=lambda w, s: setattr(
            w, "text", "Play next: on" if s == "down" else "Play next: off"))
        row.add_widget(self.auto)
        self._button(row, "List", self.toggle_list)
        self._button(row, "Clear", self.clear)
        self.body.add_widget(row)

        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        self.list_view = ScrollView(do_scroll_x=False, size_hint_y=None, height=0,
                                    opacity=0, disabled=True)
        self.list_view.add_widget(self.list_box)
        self.body.add_widget(self.list_view)
        self._buttons()

    def _button(self, row, text, on_release, **kw):
        b = Button(text=text, font_size=sp(14), **kw)
        b.bind(on_release=lambda *a: on_release())
        row.add_widget(b)
        return b

    @property
    def current(self):
        return self.files[self.index] if 0 <= self.index < len(self.files) else None

    # -- the list ---------------------------------------------------------
    def choose(self):
        from screens.vault_screen import pick_files
        pick_files("Add which files?", "Add", self.add,
                   filters=[lambda folder, f: bool(core.kind(f))], multi=True)

    def open_path(self, path, *more):
        """Files handed over together: they are the list, starting at the first."""
        self._stop()
        self.files, self.index = core.media([path, *more]), -1
        if self.files:
            self.show(0)
        else:
            self.clear()

    def add(self, paths):
        was = len(self.files)
        self.files = core.media(self.files + list(paths))
        if len(self.files) > was and self.index < 0:
            self.show(0)
        else:
            self._buttons()
            self._fill_list()
            self._say()

    def clear(self):
        self._stop()
        self.files, self.index = [], -1
        self.stage.clear_widgets()
        self.bar.height = 0
        self.info.text = NOTHING
        self._buttons()
        self._fill_list()

    def remove(self, i):
        """One file off the list; the file itself is not touched."""
        if not 0 <= i < len(self.files):
            return
        here = i == self.index
        del self.files[i]
        if not self.files:
            return self.clear()
        if i < self.index:
            self.index -= 1
        if here:
            self.show(min(i, len(self.files) - 1))
        else:
            self._buttons()
            self._fill_list()
            self._say()

    def toggle_list(self):
        on = self.list_view.disabled
        self.list_view.height = dp(170) if on else 0
        self.list_view.opacity, self.list_view.disabled = (1, False) if on else (0, True)
        self._fill_list()

    def _fill_list(self):
        self.list_box.clear_widgets()
        if self.list_view.disabled:
            return
        for i, path in enumerate(self.files):
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
            b = Button(text=f"{i + 1}.  {os.path.basename(path)}  ({core.kind(path)})",
                       font_size=sp(12), halign="left", valign="middle", shorten=True,
                       shorten_from="center")
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
            b.bind(on_release=lambda w, i=i: self.show(i))
            if i == self.index:
                b.background_color = theme.ACCENT
            row.add_widget(b)
            self._button(row, "x", lambda i=i: self.remove(i), size_hint_x=None, width=dp(44))
            self.list_box.add_widget(row)

    # -- showing one ------------------------------------------------------
    def step(self, by):
        if len(self.files) > 1:
            self.show((self.index + by) % len(self.files))

    def show(self, i):
        if not 0 <= i < len(self.files):
            return
        self._stop()
        self.index, path = i, self.files[i]
        kind = core.kind(path)
        self.stage.clear_widgets()
        self.bar.height = 0 if kind == "picture" or (kind == "video" and ANDROID) else dp(30)
        self.time.text, self.seek.value = "", 0
        self._say()
        self._buttons()
        self._fill_list()
        if not os.path.isfile(path):
            return self._message(f"This file is gone:\n{os.path.basename(path)}")
        getattr(self, "_show_" + kind)(path)

    def _message(self, text):
        self.stage.clear_widgets()
        self.caption.text = text
        self.stage.add_widget(self.caption)

    def _say(self):
        if self.current:
            self.info.text = (f"{self.index + 1} of {len(self.files)}   "
                              f"{os.path.basename(self.current)}")

    def _buttons(self):
        many = len(self.files) > 1
        self.prev_btn.disabled = self.next_btn.disabled = not many
        kind = core.kind(self.current) if self.current else ""
        self.play_btn.disabled = kind not in ("video", "sound")
        self.play_btn.text = "Play"

    def _show_picture(self, path):
        self.stage.add_widget(self.area)
        self.area.turn = 0
        self.area.fit()
        self.area.picture.texture = None
        self.area.picture.source = ""
        if path.lower().endswith(".gif"):                 # Kivy plays these
            self.area.picture.source = path
            return
        ticket = self._ticket

        def work():
            got = read_picture(path)
            Clock.schedule_once(lambda dt: self._picture_ready(ticket, path, got))

        threading.Thread(target=work, daemon=True).start()

    def _picture_ready(self, ticket, path, got):
        if ticket != self._ticket:                        # another file since
            return
        if not got:
            return self._message(f"Can't show this picture:\n{os.path.basename(path)}")
        self.area.picture.texture = texture_of(got)

    def _show_sound(self, path):
        self._message(mini_player.clean_title(os.path.basename(path)))
        self.time.text = "Opening..."
        ticket = self._ticket

        def work():
            with mini_player._loading:
                if ticket != self._ticket:
                    return
                sound = mini_player.streamed(path)
            Clock.schedule_once(lambda dt: self._sound_ready(ticket, path, sound))

        if ANDROID:                                       # Kivy's own loader streams there
            self._sound_ready(ticket, path, mini_player.load_sound(path))
        else:
            threading.Thread(target=work, daemon=True).start()

    def _sound_ready(self, ticket, path, sound):
        if sound is None and not ANDROID and ticket == self._ticket:
            from kivy.core.audio import SoundLoader
            sound = SoundLoader.load(path)
        if ticket != self._ticket:                        # another file since
            if sound:
                sound.unload()
            return
        self.sound = sound
        if not sound:
            self.time.text = "Can't play"
            return
        mini_player.close_open()                          # one sound at a time
        sound.volume = music_prefs.load_volume()
        self._play()

    def _show_video(self, path):
        if ANDROID:                                       # Kivy can't draw video there
            self._message(f"{os.path.basename(path)}\n\nPress Play to watch it.")
            return
        try:
            from screens.ffvideo import Video
            self.video = Video(path, state="play", fit_mode="contain")
        except Exception as e:
            return self._message(f"Can't play this video:\n{e}")
        self.stage.add_widget(self.video)
        self.video.bind(eos=self._video_ended)
        self.play_btn.text = "Pause"
        self._tick_ev = Clock.schedule_interval(self._tick, 0.25)

    # -- playing ----------------------------------------------------------
    def toggle(self):
        path = self.current
        if path is None:
            return
        if core.kind(path) == "video":
            if ANDROID:
                from screens.video_player_screen import _play_native
                try:
                    _play_native([path], 0)
                except Exception as e:
                    self._message(f"Could not start the player: {e}")
            elif self.video is not None:
                playing = self.video.state == "play"
                self.video.state = "pause" if playing else "play"
                self.play_btn.text = "Play" if playing else "Pause"
        elif self.sound:
            if self.play_btn.text == "Pause":
                self._paused_at = self.sound.get_pos()
                self.sound.stop()
                self.play_btn.text = "Play"
            else:
                self._play()

    def _play(self):
        at = self._paused_at or 0
        self.sound.play()
        if at:
            self.sound.seek(at)
        self.play_btn.text = "Pause"
        if self._tick_ev is None:
            self._tick_ev = Clock.schedule_interval(self._tick, 0.25)

    def _length(self):
        if self.video is not None:
            return max(0, self.video.duration or 0)
        return float(getattr(self.sound, "length", 0) or 0) if self.sound else 0

    def _tick(self, dt):
        length = self._length()
        if self.video is not None:
            at = self.video.position
        elif self.sound:
            if self.play_btn.text != "Pause":
                return
            if self.sound.state != "play":                # it reached the end
                self._paused_at = 0
                self.play_btn.text = "Play"
                return self._ended()
            at = self.sound.get_pos()
        else:
            return
        self.time.text = mini_player.fmt_time(at) + (
            f" / {mini_player.fmt_time(length)}" if length else "")
        if length and not self._seeking:
            self.seek.value = mini_player.clamp(at / length)

    def _video_ended(self, video, eos):
        if eos:
            self.play_btn.text = "Play"
            # not from inside the player's own callback: it is about to be unloaded
            Clock.schedule_once(lambda dt: self._ended(), 0)

    def _ended(self):
        if self.auto.state == "down" and self.index + 1 < len(self.files):
            self.show(self.index + 1)

    def _seek_down(self, slider, touch):
        if slider.collide_point(*touch.pos):
            self._seeking = True

    def _seek_up(self, slider, touch):
        if not self._seeking:
            return
        self._seeking = False
        if self.video is not None:
            self.video.seek(slider.value)
        elif self.sound and self._length():
            at = slider.value * self._length()
            if self.play_btn.text == "Pause":
                self.sound.seek(at)
            else:
                self._paused_at = at

    def _stop(self):
        """Let go of whatever is playing; a file still being opened is dropped."""
        self._ticket += 1
        self._paused_at = 0
        if self._tick_ev is not None:
            self._tick_ev.cancel()
            self._tick_ev = None
        if self.sound:
            self.sound.stop()
            self.sound.unload()
            self.sound = None
        if self.video is not None:
            self.video.unbind(eos=self._video_ended)
            self.video.state = "stop"
            self.video.unload()
            self.video = None
        self.stage.clear_widgets()

    def on_leave(self, *a):
        self._stop()

    def on_enter(self, *a):
        if self.current and not self.stage.children:
            self.show(self.index)
