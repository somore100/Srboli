# screens/calm_games_screen.py - Little Games: a path for the ball, a squishy toy and a
# dirty window. Nothing to lose and no clock. Logic: core/calm_core.py.
import random

from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Mesh, Rectangle, Triangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.stencilview import StencilView

from core import calm_core as core
from core import theme
from screens.scaffold import ToolScreen

OFF = (0.25, 0.25, 0.25, 1)
TOYS = ((0.98, 0.55, 0.66), (0.45, 0.78, 0.95), (0.62, 0.86, 0.45), (0.98, 0.78, 0.33),
        (0.72, 0.6, 0.95))


class Play(StencilView):
    """One game's picture. Subclasses draw, step and take the finger."""

    def __init__(self, say, **kw):
        super().__init__(**kw)
        self.say = say
        self._touch = None
        self.bind(pos=lambda *a: self.draw(), size=lambda *a: self.draw())
        self.fresh()

    def on_touch_down(self, touch):
        if self._touch is not None or not self.collide_point(*touch.pos) \
                or getattr(touch, "is_mouse_scrolling", False):
            return False
        self._touch = touch
        touch.grab(self)
        self.press(*touch.pos)
        self.draw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is self:
            self.drag(*touch.pos)
            self.draw()
            return True
        return False

    def on_touch_up(self, touch):
        if touch.grab_current is self:
            touch.ungrab(self)
            self._touch = None
            self.lift()
            return True
        return False

    def lift(self):
        pass

    def tick(self, dt):
        pass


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

    def dig(self, x, y):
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
            elif self.sand.missed:
                self.say("Missed the cup. Press Again.")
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

    def fresh(self):
        self.blob = core.Blob()
        self.say("Poke it, or pull an edge and let go.")
        self.draw()

    def next(self):
        self.colour = (self.colour + 1) % len(TOYS)
        self.fresh()

    def radius(self):
        return min(self.width, self.height) * 0.3

    def local(self, x, y):
        r = self.radius() or 1
        return (x - self.center_x) / r, (y - self.center_y) / r

    def press(self, x, y):
        px, py = self.local(x, y)
        if (px * px + py * py) ** 0.5 > 0.7:
            self.blob.grab(px, py)
        else:
            self.blob.poke(px, py)

    def drag(self, x, y):
        self.blob.drag(*self.local(x, y))

    def lift(self):
        self.blob.release()

    def tick(self, dt):
        if self.blob.moving():
            self.blob.step(dt)
            self.draw()

    def draw(self):
        if not hasattr(self, "blob"):
            return
        r, cx, cy = self.radius(), self.center_x, self.center_y
        ring = [(cx + x * r, cy + y * r) for x, y in map(self.blob.point, range(self.blob.n))]
        verts = [cx, cy, 0, 0]
        for x, y in ring + ring[:1]:
            verts += [x, y, 0, 0]
        self.canvas.clear()
        with self.canvas:
            Color(*TOYS[self.colour], 1)
            Mesh(vertices=verts, indices=list(range(len(ring) + 2)), mode="triangle_fan")
            Line(points=[v for p in ring for v in p], close=True, width=dp(2))
            # the face wobbles with the toy
            top = self.blob.off[self.blob.n // 4]
            fx, fy = cx + top[0] * r * 0.4, cy + top[1] * r * 0.4
            Color(0.1, 0.1, 0.14, 1)
            for side in (-1, 1):
                Ellipse(pos=(fx + side * r * 0.25 - r * 0.07, fy + r * 0.08),
                        size=(r * 0.14, r * 0.18))
            Line(bezier=[fx - r * 0.22, fy - r * 0.15, fx, fy - r * 0.38, fx + r * 0.22,
                         fy - r * 0.15], width=dp(2))


class WipePlay(Play):
    scene = 0

    def fresh(self):
        self.wipe = core.Wipe()
        rng = random.Random(self.scene)
        self.hills = [(rng.random(), rng.uniform(0.25, 0.5)) for _ in range(3)]
        self.sun = (rng.uniform(0.15, 0.75), rng.uniform(0.68, 0.82))
        self.say("Rub the window clean.")
        self.draw()

    def next(self):
        self.scene += 1
        self.fresh()

    def rub(self, x, y):
        if not self.width or not self.height:
            return
        self.wipe.rub((x - self.x) / self.width * self.wipe.cols,
                      (self.top - y) / self.height * self.wipe.rows)
        share = self.wipe.clean()
        self.say("Spotless. Press Next." if share >= 1 else f"{share * 100:.0f}% clean")

    press = drag = rub

    def draw(self):
        if not hasattr(self, "wipe"):
            return
        w, h, x, y = self.width, self.height, self.x, self.y
        self.canvas.clear()
        with self.canvas:
            Color(0.55, 0.8, 0.98, 1)
            Rectangle(pos=self.pos, size=self.size)
            Color(1, 0.87, 0.3, 1)
            r = min(w, h) * 0.09
            Ellipse(pos=(x + self.sun[0] * w, y + self.sun[1] * h), size=(2 * r, 2 * r))
            for i, (at, high) in enumerate(self.hills):
                Color(0.3 - i * 0.04, 0.68 - i * 0.1, 0.35, 1)
                Triangle(points=[x + (at - 0.55) * w, y, x + at * w, y + high * h,
                                 x + (at + 0.55) * w, y])
            cw, ch = w / self.wipe.cols, h / self.wipe.rows
            for row, cells in enumerate(self.wipe.dirt):
                for col, dirt in enumerate(cells):
                    if dirt > 0:
                        shade = 0.03 * ((col * 5 + row * 11) % 4)
                        Color(0.42 - shade, 0.36 - shade, 0.3 - shade, 0.96 * dirt)
                        Rectangle(pos=(x + col * cw, self.top - (row + 1) * ch), size=(cw + 1, ch + 1))


GAMES = (("sand", "Clear the path", SandPlay), ("squish", "Squish", SquishPlay),
         ("wipe", "Wipe clean", WipePlay))


class CalmGamesScreen(ToolScreen):
    title = "Little Games"

    def __init__(self, **kw):
        super().__init__(**kw)
        self._ev = None
        tabs = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(4))
        self.tabs = {}
        for key, label, _cls in GAMES:
            b = Button(text=label, font_size=sp(13))
            b.bind(on_release=lambda w, k=key: self.show_game(k))
            tabs.add_widget(b)
            self.tabs[key] = b
        self.body.add_widget(tabs)
        self.hint = Label(text="", font_size=sp(12), color=theme.MUTED, size_hint_y=None,
                          height=dp(34), halign="center", valign="middle")
        self.hint.bind(size=lambda w, v: setattr(w, "text_size", v))
        self.body.add_widget(self.hint)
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

    def _say(self, text):
        self.hint.text = text

    def on_enter(self, *a):
        self._ev = Clock.schedule_interval(lambda dt: self.game.tick(dt), 1 / 60)

    def on_leave(self, *a):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None
