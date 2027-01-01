# screens/image_viewer_screen.py - "Image Viewer": one picture large, with the others in
# its folder a swipe away. Pinch, double-tap or the mouse wheel zooms.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import threading

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import PopMatrix, PushMatrix, Rotate
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.scatter import Scatter
from kivy.uix.stencilview import StencilView

from core import image_view_core as core
from core import svg_core
from core import theme
from core.file_inspect_core import human_size
from screens.scaffold import ToolScreen

SWIPE = dp(60)


class _Area(StencilView, FloatLayout):
    """The picture, zoomed and moved inside its frame."""

    def __init__(self, on_step, **kw):
        super().__init__(**kw)
        self.on_step, self.turn = on_step, 0
        self.scatter = Scatter(do_rotation=False, scale_min=1, scale_max=8,
                               size_hint=(None, None), auto_bring_to_front=False)
        self.picture = Image(fit_mode="contain")
        with self.picture.canvas.before:
            PushMatrix()
            self._rot = Rotate(angle=0)
        with self.picture.canvas.after:
            PopMatrix()
        self.scatter.add_widget(self.picture)
        self.add_widget(self.scatter)
        self.bind(pos=self.fit, size=self.fit)

    def fit(self, *a):
        """Whole picture in view, not zoomed."""
        self.scatter.scale = 1
        self.scatter.size = self.size
        self.scatter.pos = self.pos
        w, h = self.size if self.turn % 180 == 0 else (self.height, self.width)
        self.picture.size = (w, h)
        self.picture.pos = ((self.width - w) / 2, (self.height - h) / 2)
        self._rot.angle = -self.turn
        self._rot.origin = (self.width / 2, self.height / 2)

    def zoom(self, factor, at):
        new = max(1.0, min(8.0, self.scatter.scale * factor))
        if new == 1.0:
            return self.fit()
        point = self.scatter.to_local(*at)
        self.scatter.scale = new
        moved = self.scatter.to_parent(*point)
        self.scatter.x += at[0] - moved[0]
        self.scatter.y += at[1] - moved[1]

    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return False
        if getattr(touch, "button", "") in ("scrollup", "scrolldown"):
            self.zoom(1.25 if touch.button == "scrolldown" else 0.8, touch.pos)
            return True
        if touch.is_double_tap:
            self.zoom(3 if self.scatter.scale == 1 else 0, touch.pos)
            return True
        touch.ud["view_from"] = touch.pos
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        start = touch.ud.pop("view_from", None)
        used = super().on_touch_up(touch)
        if start and self.scatter.scale == 1:
            self.scatter.pos = self.pos                  # a drag does not move a whole picture
            dx, dy = touch.x - start[0], touch.y - start[1]
            if abs(dx) > SWIPE and abs(dx) > 2 * abs(dy):
                self.on_step(-1 if dx > 0 else 1)
                return True
        return used


def read_picture(path):
    """(size on screen, RGBA bytes, the file's own size), or False. Off the screen's thread."""
    try:
        from PIL import Image as Pil, ImageOps
        if svg_core.is_svg(path):                       # drawn big enough to zoom into
            im, size = svg_core.render(path, long_side=2048)
            return im.size, im.tobytes(), size
        with Pil.open(path) as im:
            size = im.size
            im = ImageOps.exif_transpose(im)             # phones store photos sideways
            im.thumbnail((core.MAX_SIDE, core.MAX_SIDE))
            im = im.convert("RGBA")
            return im.size, im.tobytes(), size
    except Exception:
        return False


def texture_of(got):
    size, data, _full = got
    texture = Texture.create(size=size, colorfmt="rgba")
    texture.blit_buffer(data, colorfmt="rgba", bufferfmt="ubyte")
    texture.flip_vertical()
    return texture


class ImageViewerScreen(ToolScreen):
    title = "Image Viewer"

    def __init__(self, **kw):
        super().__init__(**kw)
        svg_core.prepare()
        self.path, self.files, self._ticket = None, [], 0
        self.info = Label(text="", size_hint_y=None, height=dp(22), font_size=sp(12),
                          color=theme.MUTED, shorten=True, shorten_from="center",
                          halign="center", valign="middle")
        self.info.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.info)
        self.area = _Area(self.step)
        self.body.add_widget(self.area)
        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(6))

        def button(text, on_release, **kw):
            b = Button(text=text, font_size=sp(14), **kw)
            b.bind(on_release=lambda *a: on_release())
            row.add_widget(b)
            return b

        self.prev_btn = button("<", lambda: self.step(-1), size_hint_x=0.5)
        button("Open a picture", self.choose, background_color=(0.2, 0.55, 0.2, 1))
        button("Rotate", self.rotate, size_hint_x=0.6)
        self.next_btn = button(">", lambda: self.step(1), size_hint_x=0.5)
        self.body.add_widget(row)
        self._say("Open a picture, or use \"Open with Srboli\" on one.")

    def _say(self, text):
        self.info.text = text
        many = len(self.files) > 1
        self.prev_btn.disabled = self.next_btn.disabled = not many

    def choose(self):
        from screens.vault_screen import pick_files
        start = os.path.dirname(self.path) if self.path and len(self.files) > 1 else None
        pick_files("Open which picture?", "Open", lambda p: self.open_path(p[0]),
                   filters=["*." + e for e in core.IMAGE_EXT] + ["*.svg", "*.svgz"]
                   + ["*." + e.upper() for e in core.IMAGE_EXT] + ["*.SVG", "*.SVGZ"], multi=False, start=start)

    def open_path(self, path, *more):
        """One picture: leaf through its folder. Several: leaf through those."""
        self.files = [path, *more] if more else core.siblings(path)
        self._show(path)

    def step(self, by):
        if len(self.files) > 1 and self.path in self.files:
            self._show(self.files[(self.files.index(self.path) + by) % len(self.files)])

    def rotate(self):
        self.area.turn = (self.area.turn + 90) % 360
        self.area.fit()

    def _show(self, path):
        self.path = path
        self.area.turn = 0
        self.area.fit()
        self._ticket += 1
        ticket = self._ticket
        self._say("Opening...")
        if path.lower().endswith(".gif"):                # Kivy plays these
            self.area.picture.source = path
            return self._describe(ticket, path, None)

        def work():
            got = read_picture(path)
            Clock.schedule_once(lambda dt: self._describe(ticket, path, got))

        threading.Thread(target=work, daemon=True).start()

    def _describe(self, ticket, path, got):
        if ticket != self._ticket:                       # another picture was asked for
            return
        if got is False:
            self.area.picture.texture = None
            return self._say(f"Can't show this picture: {os.path.basename(path)}")
        parts = [os.path.basename(path)]
        if got:
            full = got[2]
            self.area.picture.source = ""
            self.area.picture.texture = texture_of(got)
            parts.append(f"{full[0]}x{full[1]}")
        try:
            parts.append(human_size(os.path.getsize(path)))
        except OSError:
            pass
        if len(self.files) > 1:
            parts.append(f"{self.files.index(path) + 1} of {len(self.files)}")
        self._say("   ".join(parts))

    # arrows on a keyboard, only while this screen is in front
    def on_enter(self, *a):
        Window.bind(on_key_down=self._key)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._key)

    def _key(self, window, key, *a):
        if key in (275, 276):
            self.step(1 if key == 275 else -1)
            return True
        return False
