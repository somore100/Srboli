# screens/calm_games_screen.py - Little Games: a path for the ball, a squishy toy, things
# to wipe clean and pipes to join. Nothing to lose and no clock. Logic: core/calm_core.py.
import random

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle, Triangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

from core import calm_core as core
from core import theme
from screens.pipes_play import PipesPlay
from screens.play_base import Play
from screens.scaffold import ToolScreen

OFF = (0.25, 0.25, 0.25, 1)
TOYS = ((0.98, 0.55, 0.66), (0.45, 0.78, 0.95), (0.62, 0.86, 0.45), (0.98, 0.78, 0.33),
        (0.72, 0.6, 0.95))


class SandPlay(Play):
    level = 1

    def fresh(self):
        self.sand = core.Sand(self.level)
        self._wait = 0.0
        self.say(f"Level {self.level}. Dig so the ball rolls into the cup.")
        self.draw()

    def cell(self):
        return min(self.width / self.sand.cols, self.height / self.sand.rows)

    def origin(self):
        size = self.cell()
        return (self.center_x - size * self.sand.cols / 2,
                self.center_y + size * self.sand.rows / 2)          # top left

    def dig(self, x, y, finger=None):
        left, top = self.origin()
        size = self.cell() or 1
        self.sand.dig((x - left) / size, (top - y) / size)

    press = drag = dig

    def tick(self, dt):
        if self.sand.won:
            return
        self._wait += dt
        if self._wait < 0.09:
            return
        self._wait = 0.0
        if self.sand.step():
            if self.sand.won:
                self.say("In the cup! Press Next.")
            elif self.sand.stuck:
                self.say("Stuck between the stones. Press Again.")
            self.draw()

    def next(self):
        if self.sand.won:
            self.level += 1
        self.fresh()

    def draw(self):
        if not hasattr(self, "sand"):
            return
        size = self.cell()
        left, top = self.origin()
        s = self.sand
        self.canvas.clear()
        with self.canvas:
            Color(0.16, 0.13, 0.11, 1)
            Rectangle(pos=(left, top - size * s.rows), size=(size * s.cols, size * s.rows))
            for r, row in enumerate(s.grid):
                for c, what in enumerate(row):
                    if what == core.EMPTY:
                        continue
                    if what == core.SAND:
                        shade = 0.03 * ((c * 7 + r * 13) % 3)
                        Color(0.87 - shade, 0.72 - shade, 0.45 - shade, 1)
                    else:
                        Color(0.48, 0.5, 0.55, 1)
                    Rectangle(pos=(left + c * size, top - (r + 1) * size), size=(size + 1, size + 1))
            cx, cr = s.cup
            x, y = left + cx * size, top - (cr + 1) * size
            Color(0.3, 0.85, 0.5, 1)
            Line(points=[x - size * 0.2, y + size, x, y, x + size, y, x + size * 1.2, y + size],
                 width=dp(1.6))
            bx, br = s.ball
            Color(0.95, 0.3, 0.3, 1)
            Ellipse(pos=(left + bx * size, top - (br + 1) * size), size=(size, size))


class SquishPlay(Play):
    colour = 0
    feel = 1
    fingers = 4

    def fresh(self):
        self.blob = core.Blob(feel=self.feel)
        self.say("Poke it, or drag to squeeze and pull. Two fingers work too.")
        self.draw()

    def next(self):
        self.colour = (self.colour + 1) % len(TOYS)
        self.fresh()

    def change_feel(self):
        self.feel = (self.feel + 1) % len(core.Blob.FEELS)
        self.fresh()

    def controls(self):
        return [(f"Feel: {core.Blob.FEELS[self.feel][0]}", self.change_feel)]

    def radius(self):
        return min(self.width, self.height) * 0.3

    def local(self, x, y):
        r = self.radius() or 1
        return (x - self.center_x) / r, (y - self.center_y) / r

    def press(self, x, y, finger):
        px, py = self.local(x, y)
        if (px * px + py * py) ** 0.5 <= 0.8:
            self.blob.poke(px, py)
        self.blob.grab(finger, px, py)

    def drag(self, x, y, finger):
        self.blob.drag(finger, *self.local(x, y))

    def lift(self, finger):
        self.blob.release(finger)

    def tick(self, dt):
        if self.blob.moving():
            self.blob.step(dt)
            self.draw()

    def draw(self):
        if not hasattr(self, "blob"):
            return
        r, cx, cy = self.radius(), self.center_x, self.center_y
        ring = [(cx + x * r, cy + y * r) for x, y in self.blob.shape()]
        verts = [cx, cy, 0, 0]
        for x, y in ring + ring[:1]:
            verts += [x, y, 0, 0]
        self.canvas.clear()
        with self.canvas:
            Color(*TOYS[self.colour], 1)
            Mesh(vertices=verts, indices=list(range(len(ring) + 2)), mode="triangle_fan")
            Line(points=[v for p in ring for v in p], close=True, width=dp(2), joint="round")
            # the face wobbles with the toy
            top = self.blob.off[self.blob.n // 4]
            fx, fy = cx + top[0] * r * 0.4, cy + top[1] * r * 0.4
            Color(0.1, 0.1, 0.14, 1)
            for side in (-1, 1):
                Ellipse(pos=(fx + side * r * 0.25 - r * 0.07, fy + r * 0.08),
                        size=(r * 0.14, r * 0.18))
            Line(bezier=[fx - r * 0.22, fy - r * 0.15, fx, fy - r * 0.38, fx + r * 0.22,
                         fy - r * 0.15], width=dp(2))


# what covers each scene, what to ask, and what to say when it is done
SCENES = {"window": ((108, 92, 76), "Rub the window clean.", "Spotless. Press Next."),
          "snow": ((236, 243, 252), "Brush the snow off.", "All cleared. Press Next."),
          "steam": ((196, 204, 210), "Wipe the steam off the glass.", "All clear. Press Next.")}


class WipePlay(Play):
    scene = 0

    def fresh(self):
        self.wipe = core.Wipe()
        self.kind = list(SCENES)[self.scene % len(SCENES)]
        rng = random.Random(self.scene)
        self.hills = [(rng.random(), rng.uniform(0.25, 0.5)) for _ in range(3)]
        self.sun = (rng.uniform(0.15, 0.75), rng.uniform(0.68, 0.82))
        self.dots = [(rng.random(), rng.random(), rng.random()) for _ in range(40)]
        self.say(SCENES[self.kind][1])
        self.draw()

    def next(self):
        self.scene += 1
        self.fresh()

    def rub(self, x, y, finger=None):
        if not self.width or not self.height:
            return
        self.wipe.rub((x - self.x) / self.width * self.wipe.cols,
                      (self.top - y) / self.height * self.wipe.rows)
        share = self.wipe.clean()
        self.say(SCENES[self.kind][2] if share >= 1 else f"{share * 100:.0f}% clean")

    press = drag = rub

    def cover(self):
        """The grime, snow or steam as a tiny picture; stretching it softens the edges."""
        red, green, blue = SCENES[self.kind][0]
        most = {"window": 245, "snow": 255, "steam": 235}[self.kind]
        data = bytearray()
        for row in range(self.wipe.rows - 1, -1, -1):       # textures start at the bottom
            for col, dirt in enumerate(self.wipe.dirt[row]):
                shade = 2 * ((col * col * 7 + row * 13 + col * row * 3) % 5)
                data += bytes((red - shade, green - shade, blue - (shade // 2), int(most * dirt)))
        tex = Texture.create(size=(self.wipe.cols, self.wipe.rows), colorfmt="rgba")
        tex.mag_filter = "linear"
        tex.blit_buffer(bytes(data), colorfmt="rgba", bufferfmt="ubyte")
        return tex

    def draw(self):
        if not hasattr(self, "wipe"):
            return
        self.canvas.clear()
        with self.canvas:
            getattr(self, "_under_" + self.kind)(self.x, self.y, self.width, self.height)
            Color(1, 1, 1, 1)
            Rectangle(pos=self.pos, size=self.size, texture=self.cover())

    def _under_window(self, x, y, w, h):
        Color(0.55, 0.8, 0.98, 1)
        Rectangle(pos=(x, y), size=(w, h))
        Color(1, 0.87, 0.3, 1)
        r = min(w, h) * 0.09
        Ellipse(pos=(x + self.sun[0] * w, y + self.sun[1] * h), size=(2 * r, 2 * r))
        for i, (at, high) in enumerate(self.hills):
            Color(0.3 - i * 0.04, 0.68 - i * 0.1, 0.35, 1)
            Triangle(points=[x + (at - 0.55) * w, y, x + at * w, y + high * h,
                             x + (at + 0.55) * w, y])

    def _under_snow(self, x, y, w, h):
        """A cottage in the pines at night."""
        u = min(w, h)
        Color(0.07, 0.1, 0.22, 1)
        Rectangle(pos=(x, y), size=(w, h))
        Color(0.95, 0.95, 0.8, 1)
        for a, b, size in self.dots:
            d = dp(1.5) + size * dp(2)
            Ellipse(pos=(x + a * w, y + h * 0.45 + b * h * 0.55), size=(d, d))
        Ellipse(pos=(x + self.sun[0] * w, y + self.sun[1] * h), size=(u * 0.13, u * 0.13))
        Color(0.75, 0.8, 0.9, 1)
        Rectangle(pos=(x, y), size=(w, h * 0.22))
        Color(0.08, 0.3, 0.22, 1)
        for at, high in ((0.1, 0.3), (0.22, 0.22), (0.86, 0.34)):
            Triangle(points=[x + (at - 0.11) * w, y + h * 0.18, x + at * w,
                             y + h * (0.18 + high), x + (at + 0.11) * w, y + h * 0.18])
        Color(0.45, 0.27, 0.18, 1)
        Rectangle(pos=(x + w * 0.38, y + h * 0.18), size=(w * 0.34, h * 0.2))
        Color(0.62, 0.2, 0.2, 1)
        Triangle(points=[x + w * 0.34, y + h * 0.38, x + w * 0.55, y + h * 0.52,
                         x + w * 0.76, y + h * 0.38])
        Color(1, 0.82, 0.35, 1)
        Rectangle(pos=(x + w * 0.43, y + h * 0.25), size=(w * 0.09, h * 0.07))
        Rectangle(pos=(x + w * 0.59, y + h * 0.18), size=(w * 0.08, h * 0.12))

    def _under_steam(self, x, y, w, h):
        """City lights at night."""
        Color(0.1, 0.09, 0.18, 1)
        Rectangle(pos=(x, y), size=(w, h))
        for i, (a, b, c) in enumerate(self.dots[:12]):
            Color(0.16, 0.17, 0.28, 1)
            Rectangle(pos=(x + i * w / 12, y), size=(w / 13, h * (0.2 + 0.45 * b)))
        for a, b, c in self.dots:
            Color(1, 0.55 + 0.4 * c, 0.3 + 0.6 * a, 0.85)
            d = dp(5) + c * dp(12)
            Ellipse(pos=(x + a * w, y + b * h * 0.6), size=(d, d))


GAMES = (("sand", "Clear the path", SandPlay), ("squish", "Squish", SquishPlay),
         ("wipe", "Wipe clean", WipePlay), ("pipes", "Pipes", PipesPlay))


class CalmGamesScreen(ToolScreen):
    title = "Little Games"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._ev = None
        tabs = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self.tabs = {}
        for key, label, _cls in GAMES:
            b = Button(text=label, font_size=sp(12))
            b.bind(on_release=lambda w, k=key: self.show_game(k))
            tabs.add_widget(b)
            self.tabs[key] = b
        self.body.add_widget(tabs)
        self.hint = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                          height=dp(34), halign="center", valign="middle")
        self.hint.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.hint)
        self.extra = BoxLayout(size_hint_y=None, height=0, spacing=dp(6))
        self.body.add_widget(self.extra)
        self.area = BoxLayout()
        self.body.add_widget(self.area)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        again = Button(text="Again", font_size=sp(14))
        again.bind(on_release=lambda *a: self.game.fresh())
        more = Button(text="Next", font_size=sp(14))
        more.bind(on_release=lambda *a: self.game.next())
        row.add_widget(again)
        row.add_widget(more)
        self.body.add_widget(row)
        self._made = {}
        self.game = None
        self.show_game("sand")

    def show_game(self, key):
        for k, b in self.tabs.items():
            b.background_color = theme.ACCENT if k == key else OFF
        cls = next(c for k, _l, c in GAMES if k == key)
        if key not in self._made:
            self._made[key] = cls(self._say)
        self.game = self._made[key]
        self.area.clear_widgets()
        self.area.add_widget(self.game)
        self._show_controls()

    def _show_controls(self):
        self.extra.clear_widgets()
        wanted = self.game.controls()
        self.extra.height = dp(36) if wanted else 0
        for text, fn in wanted:
            b = Button(text=text, font_size=sp(12), background_color=OFF)
            b.bind(on_release=lambda *a, f=fn: (f(), self._show_controls()))
            self.extra.add_widget(b)

    def _say(self, text):
        self.hint.text = text

    def on_enter(self, *a):
        self._ev = Clock.schedule_interval(lambda dt: self.game.tick(dt), 1 / 60)

    def on_leave(self, *a):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None
