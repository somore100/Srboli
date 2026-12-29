# screens/sticker_screen.py - "Sticker & GIF Maker": a video or a picture in, a
# GIF or a 512x512 sticker out, with the background taken away if asked.
# Logic: core/sticker_core.py. The source file is never changed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import tempfile
import threading

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.filechooser import FileChooserIconView
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.slider import Slider
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

from core import sticker_core as core
from core import theme
from core.advanced import Advanced
from core.sliders import number_label
from screens.scaffold import ToolScreen

KINDS = {"GIF": "gif", "Sticker (WebP 512x512)": "sticker"}
NONE, GREEN, BLACK, WHITE, OTHER, AI = ("Keep the background", "Remove green screen", "Remove black",
                                        "Remove white", "Remove a colour (#rrggbb)", "Remove with AI")


def _label(text, **kw):
    lb = Label(text=text, font_size=sp(12), halign="left", valign="middle", **kw)
    lb.bind(size=lambda w, v: setattr(w, "text_size", v))
    return lb


class StickerScreen(ToolScreen):
    title = "Sticker & GIF Maker"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.path, self.busy, self.out = "", False, ""
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        pick = Button(text="Choose a video or picture", font_size=sp(13))
        pick.bind(on_release=lambda *a: self.choose())
        row.add_widget(pick)
        self.body.add_widget(row)
        self.file_lbl = _label("Nothing chosen yet.", size_hint_y=None, height=dp(22), shorten=True,
                           shorten_from="left", color=theme.MUTED)
        self.body.add_widget(self.file_lbl)

        adv = self.advanced = Advanced()
        cut = BoxLayout(size_hint_y=None, height=dp(36), spacing=theme.PAD["s"])
        rate = BoxLayout(size_hint_y=None, height=dp(36), spacing=theme.PAD["s"])
        self.inputs = {}
        for key, text, value in (("start", "Start (s)", "0"), ("length", "Length (s)", "3"),
                                 ("fps", "Pictures per second", "10")):
            into = rate if key == "fps" else cut
            into.add_widget(_label(text))
            box = TextInput(text=value, multiline=False, font_size=sp(13), size_hint_x=None,
                            width=dp(46))
            self.inputs[key] = box
            into.add_widget(box)
        self.body.add_widget(cut)
        adv.add(rate)

        choices = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.kind_sp = Spinner(text="GIF", values=list(KINDS), font_size=sp(13))
        backgrounds = [NONE, GREEN, BLACK, WHITE, OTHER] + ([AI] if core.ai_available() else [])
        self.back_sp = Spinner(text=NONE, values=backgrounds, font_size=sp(13))
        choices.add_widget(self.kind_sp)
        choices.add_widget(self.back_sp)
        self.body.add_widget(choices)

        # how much of the background goes: only shown while a background is being removed
        self.help = _label("", size_hint_y=None, height=0, color=theme.MUTED)
        self.body.add_widget(self.help)
        tune = BoxLayout(size_hint_y=None, height=0, spacing=theme.PAD["s"])
        self.tune = tune
        self.strength = Slider(min=10, max=200, value=80, step=1)
        for text, step in (("Less", -5), (None, 0), ("More", 5)):
            if text is None:
                tune.add_widget(self.strength)
                tune.add_widget(number_label(self.strength, "How much to remove", width=36))
                continue
            b = Button(text=text, font_size=sp(12), size_hint_x=None, width=dp(56))
            b.bind(on_release=lambda w, s=step: self.nudge(s))
            tune.add_widget(b)
        self.colour_in = TextInput(text="#3355ff", multiline=False, font_size=sp(12),
                                   size_hint_x=None, width=dp(84))
        self.body.add_widget(tune)
        self.back_sp.bind(text=lambda *a: self._show_tune())
        self._retry = Clock.create_trigger(lambda dt: self._auto_preview(), 0.6)
        self.strength.bind(value=lambda *a: self._retry())

        go = BoxLayout(size_hint_y=None, height=dp(56), spacing=theme.PAD["s"])
        look = Button(text="Preview first frame", font_size=sp(13), size_hint_y=None,
                      height=dp(42))
        look.bind(on_release=lambda *a: self.run(preview=True))
        make = Button(text="Make it", font_size=sp(17), background_color=(0.25, 0.6, 0.35, 1))
        make.bind(on_release=lambda *a: self.run())
        go.add_widget(make)
        self.body.add_widget(go)
        adv.add(look)
        self.body.add_widget(adv)

        self.preview = Image(fit_mode="contain", opacity=0)     # no white box before a picture
        self.preview.bind(texture=lambda w, t: setattr(w, "opacity", 1 if t else 0))
        self.preview.bind(pos=self._checker, size=self._checker)
        self.body.add_widget(self.preview)
        self.status = Label(size_hint_y=None, height=dp(56), font_size=sp(12), color=theme.MUTED,
                            halign="center", valign="middle")
        self.status.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.status)
        self.say("A black background also takes dark parts of the subject with it."
                 if not core.on_android() else "Keep videos short: a phone takes a while per frame.")
        self._show_tune()          # the hidden slider row starts hidden, not drawn over things

    def _checker(self, w, *a):
        """Squares behind the picture, so see-through parts can be told apart."""
        w.canvas.before.clear()
        side = dp(12)
        with w.canvas.before:
            for row in range(int(w.height // side)):
                for col in range(int(w.width // side)):
                    Color(*((0.30, 0.31, 0.34, 1) if (row + col) % 2 else (0.20, 0.21, 0.24, 1)))
                    Rectangle(pos=(w.x + col * side, w.y + row * side), size=(side, side))

    def _show_tune(self):
        choice = self.back_sp.text
        on = choice not in (NONE, AI)
        self.help.text = "How much to remove: More takes more, Less keeps more." if on else ""
        self.help.height = dp(22) if on else 0
        self.tune.height = dp(40) if on else 0
        self.tune.opacity = 1 if on else 0
        self.tune.disabled = not on
        if self.colour_in.parent and choice != OTHER:
            self.tune.remove_widget(self.colour_in)
        elif not self.colour_in.parent and choice == OTHER:
            self.tune.add_widget(self.colour_in)
        if on:
            self._auto_preview()

    def nudge(self, step):
        self.strength.value = max(self.strength.min,
                                  min(self.strength.max, self.strength.value + step))

    def _auto_preview(self):
        """Show what the new setting does, without pressing Preview."""
        if self.busy:
            self._retry()
        elif self.path and self.back_sp.text not in (NONE, AI):
            self.run(preview=True)

    def say(self, message):
        self.status.text = message

    def send_out(self):
        return {"files": [self.out]}

    def use(self, path):
        self.path = path
        self.file_lbl.text = path

    def choose(self):
        home = os.path.expanduser("~")
        if core.on_android():
            from core import android_storage
            home = android_storage.shared_storage_root() or home
        chooser = FileChooserIconView(path=os.path.dirname(self.path) or home)
        use = Button(text="Use this file", size_hint_y=None, height=dp(44))
        lay = BoxLayout(orientation="vertical")
        lay.add_widget(chooser)
        lay.add_widget(use)
        pop = Popup(title="Choose a video or picture", content=lay, size_hint=(0.92, 0.92))

        def pick(*a):
            pop.dismiss()
            if chooser.selection:
                self.use(chooser.selection[0])
        use.bind(on_release=pick)
        pop.open()

    def options(self):
        """Everything the job needs, read from the screen; ValueError when a box is wrong."""
        start, length = (float(self.inputs[k].text.replace(",", ".")) for k in ("start", "length"))
        fps = int(self.inputs["fps"].text)
        choice = self.back_sp.text
        mode = {NONE: "none", GREEN: "green", AI: "ai"}.get(choice, "colour")
        colour = {BLACK: (0, 0, 0), WHITE: (255, 255, 255)}.get(choice, (0, 0, 0))
        if choice == OTHER:
            h = self.colour_in.text.strip().lstrip("#")
            if len(h) != 6:
                raise ValueError
            colour = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        return dict(start=start, length=length, fps=fps), dict(
            mode=mode, colour=colour, tolerance=self.strength.value), KINDS[self.kind_sp.text]

    def out_dir(self):
        if core.on_android():       # one place Gallery shows, wherever the source was
            from core import android_storage
            return os.path.join(android_storage.shared_storage_root(), "Pictures", "Srboli stickers")
        return os.path.join(os.path.dirname(os.path.abspath(self.path)), "Srboli stickers")

    def run(self, preview=False):
        if self.busy:
            return
        if not self.path:
            return self.say("Choose a video or a picture first.")
        try:
            cut, back, kind = self.options()
        except ValueError:
            return self.say("Check the numbers (and the colour, like #3355ff).")
        if preview:                                     # one frame is enough
            cut.update(length=0.1)
        path, out_dir = self.path, self.out_dir()
        self.busy = True
        self.say("Working...")

        def progress(what):
            return lambda n, total: Clock.schedule_once(
                lambda dt: self.busy and self.say(f"{what} {n} of {total}..."))

        def work():
            out, about, error = "", "", ""
            try:
                frames, times = core.load_frames(path, progress=progress("Reading frame"), **cut)
                if preview:
                    frames, times = frames[:1], times[:1]
                frames = core.cut_out(frames, progress=progress("Cutting out"), **back)
                if preview:
                    fd, out = tempfile.mkstemp(suffix=".png", prefix="srboli-sticker-")
                    os.close(fd)
                    frames[0].save(out)
                else:
                    stem = os.path.splitext(os.path.basename(path))[0]
                    out, about = core.save(frames, times, out_dir, stem, kind)
            except Exception as e:
                error = str(e) or "That did not work."
            finally:
                if core.on_android():
                    from jnius import detach
                    detach()
            Clock.schedule_once(lambda dt: self._done(out, about, error, preview))

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def _done(self, out, about, error, preview):
        self.busy = False
        if error:
            return self.say(error)
        self.out = out
        self.preview.source = out
        self.preview.reload()
        if preview:
            return self.say("This is how the first frame will look.")
        where = out
        if core.on_android():
            from core import android_media, android_storage
            android_media.scan_file(out)
            where = android_storage.friendly(out) + "\nIt is also in Gallery."
        self.say(f"Saved ({about}):\n{where}")
