# screens/video_player_screen.py - Video Player: watch a batch of videos one after
# another, renaming or deleting them as you go. On the desktop the picture is drawn
# in the tool from the computer's ffmpeg (screens/ffvideo.py); on Android, where Kivy
# has no video backend, the videos play in a native full-screen player
# (java/.../VideoActivity.java).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.uix.togglebutton import ToggleButton
from kivy.utils import platform

from core import sliders, theme
from core import video_player_core as core
from core import video_stream
from core.android_storage import shared_storage_root
from screens.dialogs import confirm_popup, message_popup
from screens.scaffold import ToolScreen

ANDROID = platform == "android"


def _fmt(seconds):
    s = max(0, int(seconds or 0))
    h, m, s = s // 3600, s // 60 % 60, s % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _btn(text, cb, **kw):
    kw.setdefault("font_size", sp(13))
    b = Button(text=text, **kw)
    b.bind(on_release=lambda *a: cb())
    return b


def _argb(colour):
    """(r, g, b, a) floats as Android's signed 32-bit colour."""
    r, g, b = (round(max(0, min(1, c)) * 255) for c in colour[:3])
    value = 0xFF000000 | r << 16 | g << 8 | b
    return value - (1 << 32)


def _play_native(paths, index, private=False):
    from jnius import autoclass
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    player = autoclass("org.somore100.srboli.VideoActivity")
    Intent = autoclass("android.content.Intent")
    ArrayList = autoclass("java.util.ArrayList")
    first = max(0, index - 100)             # an intent has a size limit
    names = ArrayList()
    for p in paths[first:first + 500]:
        names.add(p)
    player.startIndex = index - first
    intent = Intent(activity, player)
    intent.putStringArrayListExtra("paths", names)
    extras = autoclass("android.os.Bundle")()   # typed: putExtra could pick another type
    extras.putInt("accent", _argb(theme.ACCENT))        # the seek bar's colour
    extras.putBoolean("private", private)
    intent.putExtras(extras)
    activity.startActivity(intent)


class VideoPlayerScreen(ToolScreen):
    title = "Video Player"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.queue = core.Queue()
        self.video = None
        self._tick_ev = None
        self._seeking = False
        self._full = None                   # the full-screen view while it is open
        self._list_wanted = False           # "List" was pressed: keep it beside the video

        adds = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        adds.add_widget(_btn("+ Videos", lambda: self._choose(folder=False)))
        adds.add_widget(_btn("+ Folder", lambda: self._choose(folder=True)))
        adds.add_widget(_btn("Clear list", self.clear))
        self.body.add_widget(adds)

        self.now = Label(text="Add some videos to start.", size_hint_y=None, height=dp(24),
                         font_size=sp(13), shorten=True, shorten_from="right",
                         halign="center", valign="middle")
        self.now.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.now)

        self.picture = BoxLayout()
        if not ANDROID:
            self.body.add_widget(self.picture)
            bar = self.bar = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
            self.picture.bind(on_touch_down=self._picture_touch)
            self.pos_label = Label(text="0:00", size_hint_x=None, width=dp(58), font_size=sp(12))
            self.seek = Slider(min=0, max=1, value=0)
            self.seek.bubble = lambda share: sliders.clock(share * (getattr(self.video, "duration", 0) or 0))
            self.seek.bind(on_touch_down=self._seek_down, on_touch_up=self._seek_up)
            self.dur_label = Label(text="0:00", size_hint_x=None, width=dp(58), font_size=sp(12))
            for w in (self.pos_label, self.seek, self.dur_label):
                bar.add_widget(w)
            self.body.add_widget(bar)

        ctl = self.ctl = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        ctl.add_widget(_btn("|< Previous", lambda: self.step(-1)))
        if not ANDROID:
            ctl.add_widget(_btn("-10s", lambda: self.jump(-10), size_hint_x=0.6))
        self.play_btn = _btn("Play", self.toggle)
        ctl.add_widget(self.play_btn)
        if not ANDROID:
            ctl.add_widget(_btn("+10s", lambda: self.jump(10), size_hint_x=0.6))
        ctl.add_widget(_btn("Next >|", lambda: self.step(1)))
        if not ANDROID:
            self.full_btn = _btn("Full screen", lambda: self.full_screen(self._full is None))
            ctl.add_widget(self.full_btn)
        self.body.add_widget(ctl)

        if not ANDROID:
            self._build_tuning()

        acts = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.auto = ToggleButton(text="Play next: on", state="down", font_size=sp(13))
        self.auto.bind(state=lambda w, s: setattr(
            w, "text", "Play next: on" if s == "down" else "Play next: off"))
        if not ANDROID:                     # the native player always goes on
            acts.add_widget(self.auto)
        acts.add_widget(_btn("Rename", self._ask_rename))
        acts.add_widget(_btn("Delete", self._ask_delete))
        if not ANDROID:
            self.list_btn = _btn("List", self.toggle_list)
            self._plain = list(self.list_btn.background_color)
            acts.add_widget(self.list_btn)
        self.body.add_widget(acts)

        sv = self.sv = ScrollView(do_scroll_x=False)
        self.list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(3))
        self.list_box.bind(minimum_height=self.list_box.setter("height"))
        sv.add_widget(self.list_box)
        self.body.add_widget(sv)
        self._layout()

    # ── speed, frames, sharpness ─────────────────────────────────────────
    def _build_tuning(self):
        self.tune = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(6))
        self.speed_pick = Spinner(text="Speed 1x", font_size=sp(12),
                                  values=[f"Speed {x:g}x" for x in video_stream.SPEEDS])
        self.fps_pick = Spinner(text=f"{video_stream.MAX_FPS} FPS max", font_size=sp(12),
                                values=[f"{n} FPS max" for n in video_stream.FPS_CHOICES])
        self.quality_pick = Spinner(text="720p", font_size=sp(12),
                                    values=list(video_stream.QUALITY))
        for pick in (self.speed_pick, self.fps_pick, self.quality_pick):
            pick.bind(text=lambda *a: self._retune())
            self.tune.add_widget(pick)
        self.tune.add_widget(_btn("< Frame", lambda: self.frame_step(-1), font_size=sp(12)))
        self.tune.add_widget(_btn("Frame >", lambda: self.frame_step(1), font_size=sp(12)))
        self.body.add_widget(self.tune)
        # what is really being drawn, so a slow video explains itself
        self.stats = Label(text="", size_hint_y=None, height=dp(18), font_size=sp(11),
                           color=theme.MUTED, halign="center", valign="middle", shorten=True)
        self.stats.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.stats)

    def choices(self):
        return {"speed": float(self.speed_pick.text.split()[1].rstrip("x")),
                "max_fps": int(self.fps_pick.text.split()[0]),
                "quality": self.quality_pick.text}

    def _retune(self):
        if self.video is not None:
            self.video.choose(**self.choices())

    def frame_step(self, by):
        if self.video is not None:
            self.video.step(by)
            self.play_btn.text = "Play"

    def faster(self, by):
        values = self.speed_pick.values
        at = values.index(self.speed_pick.text) + by
        self.speed_pick.text = values[max(0, min(len(values) - 1, at))]

    def _say_stats(self):
        v = self.video
        source = v.media
        text = (f"File: {source['source_width']}x{source['source_height']} at "
                f"{source['source_fps']:.3g} FPS")
        if v.state != "play":
            text += f"  -  frame {v.frame + 1}"
        elif v.behind:
            text = f"Drawing {v.live_fps} FPS: can't keep up. Try Fast or fewer FPS.  " + text
        elif v.live_fps:
            text += f"  -  drawing {v.live_fps} FPS"
        self.stats.text = text

    # ── room for the picture ─────────────────────────────────────────────
    def _layout(self):
        """While something plays, the picture gets all the room; otherwise the list does."""
        if ANDROID:
            return
        playing = self.video is not None
        if self._full is None:
            self.picture.size_hint_y = 1 if playing else None
            if not playing:
                self.picture.height = 0
        show = not playing or self._list_wanted
        self.sv.size_hint_y = None if playing else 1
        self.sv.height = dp(150) if playing and show else 0
        self.sv.opacity, self.sv.disabled = (1, False) if show else (0, True)

    def toggle_list(self):
        self._list_wanted = not self._list_wanted
        self.list_btn.background_color = theme.ACCENT if self._list_wanted else self._plain
        self._layout()

    def full_screen(self, on):
        """Only the picture and its controls, over the whole display."""
        if ANDROID or on == (self._full is not None) or (on and self.video is None):
            return
        parts = (self.picture, self.bar, self.ctl)
        if on:
            # a short window keeps the room for the picture; the keys still work there
            if Window.height >= dp(600):
                parts += (self.tune,)
            self._parts = parts
            self._places = [self.body.children.index(w) for w in parts]
            self._was_full = Window.fullscreen
            view = self._full = ModalView(size_hint=(1, 1), auto_dismiss=False)
            box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(6))
            for w in parts:
                self.body.remove_widget(w)
                box.add_widget(w)
            self.picture.size_hint_y = 1
            view.add_widget(box)
            view.open(animation=False)
            Window.fullscreen = "auto"
            Window.bind(on_key_down=self._full_key)
            self.full_btn.text = "Exit full"
        else:
            view, self._full = self._full, None
            parts = self._parts
            Window.unbind(on_key_down=self._full_key)
            box = self.picture.parent
            for w, place in sorted(zip(parts, self._places), key=lambda p: p[1]):
                box.remove_widget(w)
                self.body.add_widget(w, index=place)
            view.dismiss(animation=False)
            Window.fullscreen = self._was_full
            self.full_btn.text = "Full screen"
            self._layout()

    def _full_key(self, window, code, *a):
        action = {27: lambda: self.full_screen(False), ord("f"): lambda: self.full_screen(False),
                  32: self.toggle, 276: lambda: self.jump(-10), 275: lambda: self.jump(10),
                  ord("n"): lambda: self.step(1), ord("p"): lambda: self.step(-1),
                  ord(","): lambda: self.frame_step(-1), ord("."): lambda: self.frame_step(1),
                  ord("["): lambda: self.faster(-1), ord("]"): lambda: self.faster(1)}.get(code)
        if action:
            action()
        return True

    def _picture_touch(self, widget, touch):
        if getattr(touch, "is_double_tap", False) and widget.collide_point(*touch.pos):
            self.full_screen(self._full is None)
            return True
        return False

    # ── the list ─────────────────────────────────────────────────────────
    def add(self, paths):
        n = self.queue.add(paths)
        self._refresh()
        return n

    def remove(self, i):
        """One video off the list; the file is not touched."""
        if i == self.queue.index:
            self._unload()
        self.queue.remove(i)
        self._refresh()

    def clear(self):
        self._unload()
        self.queue.clear()
        self._refresh()

    def _refresh(self):
        self.list_box.clear_widgets()
        for i, path in enumerate(self.queue.items):
            b = _btn(f"{i + 1}.  {os.path.basename(path)}", lambda i=i: self.open(i),
                     size_hint_y=None, height=dp(38), halign="left", valign="middle",
                     shorten=True, shorten_from="right")
            b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
            if i == self.queue.index:
                b.background_color = theme.ACCENT
            row = BoxLayout(size_hint_y=None, height=dp(38), spacing=dp(4))
            row.add_widget(b)
            row.add_widget(_btn("x", lambda i=i: self.remove(i), size_hint=(None, None),
                                width=dp(44), height=dp(38)))
            self.list_box.add_widget(row)
        path = self.queue.current
        self.now.text = (f"{self.queue.index + 1} / {len(self.queue.items)}   "
                         f"{os.path.basename(path)}" if path else "Add some videos to start.")

    def _choose(self, folder):
        chooser = FileChooserListView(
            path=shared_storage_root(), dirselect=folder, multiselect=not folder,
            filters=[] if folder else [lambda d, f: core.is_video(f)])
        box = BoxLayout(orientation="vertical", spacing=dp(6))
        box.add_widget(chooser)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        box.add_widget(row)
        pop = Popup(title="Choose a folder" if folder else "Choose videos (several can be picked)",
                    content=box, size_hint=(0.95, 0.92))

        def done():
            picked = list(chooser.selection) or ([chooser.path] if folder else [])
            pop.dismiss()
            if picked and not self.add(picked):
                message_popup("Video Player", "No new videos there.")

        row.add_widget(_btn("Add this folder" if folder else "Add", done))
        row.add_widget(_btn("Cancel", pop.dismiss))
        pop.open()

    # ── playing ──────────────────────────────────────────────────────────
    def play(self, path, *more):
        """Open videos handed over by "Open with": the first plays, the rest queue."""
        self.queue.add([path, *more])
        if path in self.queue.items:
            self.open(self.queue.items.index(path))

    def open(self, i):
        if self.queue.select(i) is None:
            return
        self._start()

    def step(self, by):
        if self.queue.step(by) is not None:
            self._start()

    def toggle(self):
        if self.queue.current is None:
            return
        if ANDROID or self.video is None:
            self._start()
        elif self.video.state == "play":
            self.video.state = "pause"
            self.play_btn.text = "Play"
        else:
            self.video.state = "play"
            self.play_btn.text = "Pause"

    def _start(self):
        self._unload()
        self._refresh()
        path = self.queue.current
        if ANDROID:
            try:
                _play_native(self.queue.items, self.queue.index)
            except Exception as e:
                message_popup("Video Player", f"Could not start the player: {e}")
            return
        try:
            from screens.ffvideo import Video
            self.video = Video(path, state="play", fit_mode="contain", **self.choices())
        except Exception as e:
            message_popup("Video Player", f"Could not play this video: {e}")
            return
        if not video_stream.has_sound():
            self.now.text += "   (no sound: ffplay not found)"
        self.video.bind(eos=self._ended)
        self.picture.add_widget(self.video)
        self.play_btn.text = "Pause"
        self._tick_ev = Clock.schedule_interval(self._tick, 0.25)
        self._layout()

    def _unload(self):
        if self._tick_ev is not None:
            self._tick_ev.cancel()
            self._tick_ev = None
        if self.video is not None:
            self.video.unbind(eos=self._ended)
            self.video.state = "stop"
            self.video.unload()
            self.picture.clear_widgets()
            self.video = None
        if not ANDROID:
            self.play_btn.text = "Play"
            self.stats.text = ""
            self.pos_label.text = self.dur_label.text = "0:00"
            self.seek.value = 0
        self._layout()

    def _ended(self, video, eos):
        if eos and self.auto.state == "down":
            # not from inside the player's own callback: it is about to be unloaded
            Clock.schedule_once(lambda dt: self.step(1), 0)
        elif eos:
            self.play_btn.text = "Play"

    def _tick(self, dt):
        v = self.video
        if v is None:
            return
        self._say_stats()
        if v.duration <= 0:
            return
        self.dur_label.text = _fmt(v.duration)
        self.pos_label.text = _fmt(v.position)
        if not self._seeking:
            self.seek.value = max(0.0, min(1.0, v.position / v.duration))

    def jump(self, seconds):
        v = self.video
        if v is not None and v.duration > 0:
            v.seek(max(0.0, min(0.99, (v.position + seconds) / v.duration)))

    def _seek_down(self, slider, touch):
        if slider.collide_point(*touch.pos):
            self._seeking = True

    def _seek_up(self, slider, touch):
        if self._seeking:
            self._seeking = False
            if self.video is not None:
                self.video.seek(slider.value)

    # ── file actions ─────────────────────────────────────────────────────
    def _ask_rename(self):
        path = self.queue.current
        if path is None:
            return
        box = BoxLayout(orientation="vertical", spacing=dp(8), padding=dp(8))
        ti = TextInput(text=os.path.splitext(os.path.basename(path))[0], multiline=False,
                       size_hint_y=None, height=dp(44))
        box.add_widget(ti)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        box.add_widget(row)
        pop = Popup(title="New name", content=box, size_hint=(0.9, None), height=dp(190))

        def go():
            pop.dismiss()
            self.rename(ti.text)

        ti.bind(on_text_validate=lambda *a: go())
        row.add_widget(_btn("Rename", go))
        row.add_widget(_btn("Cancel", pop.dismiss))
        pop.open()

    def rename(self, name):
        self._unload()                      # some systems keep a playing file locked
        ok, msg = self.queue.rename(name)
        self._refresh()
        if not ok:
            message_popup("Rename", msg)

    def _ask_delete(self):
        path = self.queue.current
        if path is None:
            return
        confirm_popup("Delete video", f"Delete {os.path.basename(path)}?", self.delete)

    def delete(self):
        was_playing = self.video is not None
        self._unload()
        ok, msg = self.queue.delete()
        self._refresh()
        if not ok:
            message_popup("Delete", msg)
        elif was_playing and self.queue.current is not None:
            self._start()
        else:
            self.now.text = msg if self.queue.current is None else self.now.text

    def on_leave(self, *a):
        self.full_screen(False)
        self._unload()
