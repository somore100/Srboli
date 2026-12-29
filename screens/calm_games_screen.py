# screens/calm_games_screen.py - Little Games: a path for the ball, a squishy toy, things
# to wipe clean and pipes to join. Nothing to lose and no clock. Logic: core/calm_core.py.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math
import random

from kivy.clock import Clock
from kivy.graphics import (Color, Ellipse, InstructionGroup, Line, Mesh, PopMatrix,
                           PushMatrix, Rectangle, Rotate, Triangle)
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
TOYS = ((1.0, 0.16, 0.56), (1.0, 0.62, 0.05), (0.42, 0.85, 0.1), (1.0, 0.84, 0.1),
        (0.16, 0.7, 1.0))                                                 # neon


class SandPlay(Play):
    level = 1
    board = None

    def fresh(self):
        self.sand = core.Sand(self.level)
        # the game moves a cell at a time; what is drawn glides between the cells
        self.at = [float(v) for v in self.sand.ball]
        self.speed, self.roll, self.squash, self.age = 0.0, 0.0, 0.0, 0.0
        self.bits = []                  # [col, row, vx, vy, life, colour]
        self.cheered = False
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
        col, row = (x - left) / size, (top - y) / size
        if self.sand.dig(col, row):
            self._spray(col, row, 4, (0.87, 0.72, 0.45), 3)

    press = drag = dig

    def _spray(self, col, row, count, colour, force):
        for _ in range(count):
            self.bits.append([col, row, random.uniform(-force, force),
                              random.uniform(-force * 1.5, 0), random.uniform(0.3, 0.7), colour])
        del self.bits[:-60]

    def tick(self, dt):
        dt = min(dt, 1 / 20)
        self.age += dt
        s = self.sand
        x, y = self.at
        tx, ty = s.ball
        if (x, y) == (tx, ty) and s.step():
            tx, ty = s.ball
            if s.stuck:
                self.say("Stuck between the stones. Press Again.")
        dx, dy = tx - x, ty - y
        far = math.hypot(dx, dy)
        if far:
            self.speed = min(15.0, max(self.speed, 3.0) + 22 * dt)      # it gathers speed
            move = min(far, self.speed * dt)
            self.at = [x + dx / far * move, y + dy / far * move]
            if move >= far:
                self.at = [float(tx), float(ty)]
            self.roll += (dx / far if dx else 0.25) * move * 120
        elif self.speed:                                                # it lands
            if self.speed > 5:
                self.squash = min(0.3, self.speed / 40)
                self._spray(tx + 0.5, ty + 1, 6, (0.95, 0.85, 0.6), 4)
            self.speed = 0.0
        self.squash = max(0.0, self.squash - dt * 1.4)
        if s.won and not far and not self.cheered:
            self.cheered = True
            self.say("In the cup! Press Next.")
            for colour in TOYS:
                self._spray(tx + 0.5, ty, 8, colour, 9)
        for b in self.bits:
            b[0] += b[2] * dt
            b[1] += b[3] * dt
            b[3] += 24 * dt
            b[4] -= dt
        self.bits = [b for b in self.bits if b[4] > 0]
        self._paint_board()
        self._paint_ball()

    def next(self):
        if self.sand.won:
            self.level += 1
        self.fresh()

    def draw(self):
        if not hasattr(self, "sand"):
            return
        if self.board is None:
            self.board, self.moving = InstructionGroup(), InstructionGroup()
            self.canvas.add(self.board)
            self.canvas.add(self.moving)
        self._painted = None
        self._paint_board()
        self._paint_ball()

    def _paint_board(self):
        """Only when something was dug or the size changed: it is many rectangles."""
        s = self.sand
        now = (tuple(map(tuple, s.grid)), tuple(self.pos), tuple(self.size))
        if now == self._painted:
            return
        self._painted = now
        size = self.cell()
        left, top = self.origin()
        add = self.board.add
        self.board.clear()
        add(Color(0.16, 0.13, 0.11, 1))
        add(Rectangle(pos=(left, top - size * s.rows), size=(size * s.cols, size * s.rows)))
        for r, row in enumerate(s.grid):
            for c, what in enumerate(row):
                if what == core.EMPTY:
                    continue
                x, y = left + c * size, top - (r + 1) * size
                open_above = r > 0 and s.grid[r - 1][c] == core.EMPTY
                if what == core.SAND:
                    shade = 0.035 * ((c * 7 + r * 13) % 3) + r * 0.005
                    add(Color(0.9 - shade, 0.74 - shade, 0.47 - shade, 1))
                    add(Rectangle(pos=(x, y), size=(size + 1, size + 1)))
                    add(Color(0.62, 0.47, 0.27, 0.7))                   # grains
                    add(Ellipse(pos=(x + size * ((c * 5 + r * 3) % 7) / 9,
                                     y + size * ((c * 3 + r * 5) % 7) / 9),
                                size=(size * 0.16, size * 0.16)))
                    light = (1, 0.91, 0.68, 1)
                else:
                    add(Color(0.46, 0.48, 0.54, 1))
                    add(Rectangle(pos=(x, y), size=(size + 1, size + 1)))
                    add(Color(0.33, 0.35, 0.41, 1))
                    add(Rectangle(pos=(x, y), size=(size + 1, size * 0.22)))
                    light = (0.68, 0.7, 0.76, 1)
                if open_above:
                    add(Color(*light))
                    add(Rectangle(pos=(x, y + size * 0.78), size=(size + 1, size * 0.22)))

    def _paint_ball(self):
        size = self.cell()
        left, top = self.origin()
        s = self.sand
        self.moving.clear()
        add = self.moving.add
        cx, cr = s.cup
        x, y = left + cx * size, top - (cr + 1) * size
        glow = 0.5 + 0.5 * math.sin(self.age * 3)
        add(Color(0.3, 0.85, 0.5, 0.12 + 0.18 * glow))
        add(Ellipse(pos=(x - size * 0.7, y - size * 0.4), size=(size * 2.4, size * 2.2)))
        add(Color(0.3, 0.85, 0.5, 1))
        add(Line(points=[x - size * 0.2, y + size, x, y, x + size, y, x + size * 1.2, y + size],
                 width=dp(2), joint="round", cap="round"))
        bx = left + self.at[0] * size + size / 2
        by = top - (self.at[1] + 1) * size
        d = size * 1.15
        w, h = d * (1 + self.squash), d * (1 - self.squash)
        add(Color(0, 0, 0, 0.3))
        add(Ellipse(pos=(bx - w * 0.45, by - h * 0.12), size=(w * 0.9, h * 0.3)))
        add(Color(0.72, 0.16, 0.2, 1))
        add(Ellipse(pos=(bx - w / 2, by), size=(w, h)))
        add(Color(0.97, 0.34, 0.33, 1))
        add(Ellipse(pos=(bx - w * 0.44, by + h * 0.1), size=(w * 0.82, h * 0.84)))
        add(PushMatrix())                                       # the stripe shows it turning
        add(Rotate(angle=-self.roll, origin=(bx, by + h / 2)))
        add(Color(1, 0.85, 0.55, 0.9))
        add(Line(ellipse=(bx - w * 0.3, by + h * 0.2, w * 0.6, h * 0.6, 20, 150), width=dp(1.3)))
        add(PopMatrix())
        add(Color(1, 1, 1, 0.75))
        add(Ellipse(pos=(bx - w * 0.28, by + h * 0.6), size=(w * 0.22, h * 0.18)))
        for col, row, _vx, _vy, life, colour in self.bits:
            add(Color(*colour, min(1, life * 2.5)))
            add(Rectangle(pos=(left + col * size, top - row * size),
                          size=(size * 0.28, size * 0.28)))


class SquishPlay(Play):
    colour = 0
    feel = 1
    fingers = 4
    face = bulging = True
    _read = False

    def _choices(self):
        """Face and bubbles, as last left."""
        from screens.settings_screen import load_settings
        saved = load_settings().get("squish") or {}
        self.face = bool(saved.get("face", True))
        self.bulging = bool(saved.get("bubbles", True))
        self._read = True

    def _switch(self, name):
        from screens.settings_screen import load_settings, save_settings
        setattr(self, name, not getattr(self, name))
        cfg = load_settings()
        cfg["squish"] = {"face": self.face, "bubbles": self.bulging}
        save_settings(cfg)
        self.draw()

    def fresh(self):
        if not self._read:
            self._choices()
        self.blob = core.Blob(feel=self.feel)
        self.say("Press and hold to squash it, drag to stretch. Two fingers squeeze.")
        self.draw()

    def next(self):
        self.colour = (self.colour + 1) % len(TOYS)
        self.fresh()

    def change_feel(self):
        self.feel = (self.feel + 1) % len(core.Blob.FEELS)
        self.fresh()

    def controls(self):
        return [(f"Feel: {core.Blob.FEELS[self.feel][0]}", self.change_feel),
                (f"Face: {'on' if self.face else 'off'}", lambda: self._switch("face")),
                (f"Bubbles: {'on' if self.bulging else 'off'}", lambda: self._switch("bulging"))]

    def radius(self):
        return min(self.width, self.height) * 0.3

    def local(self, x, y):
        r = self.radius() or 1
        return (x - self.center_x) / r, (y - self.center_y) / r

    def press(self, x, y, finger):
        px, py = self.local(x, y)
        far = math.hypot(px, py)
        if far <= 0.8:
            self.blob.poke(px, py, 1.6)
        if far <= 1.5:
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
        mid = self.blob.warp(0, 0)
        mx, my = cx + mid[0] * r, cy + mid[1] * r
        colour = TOYS[self.colour]

        def fan(points, x, y):
            verts = [x, y, 0, 0]
            for px, py in points + points[:1]:
                verts += [px, py, 0, 0]
            Mesh(vertices=verts, indices=list(range(len(points) + 2)), mode="triangle_fan")

        def shrunk(share, up=0.0):
            return [(mx + (px - mx) * share, my + (py - my) * share + up) for px, py in ring]

        low, high = min(p[1] for p in ring), max(p[1] for p in ring)
        wide = max(p[0] for p in ring) - min(p[0] for p in ring)
        bulges = [(cx + x * r, cy + y * r, d * r) for x, y, d in self.blob.lobes() if self.bulging]

        def drops(share, up=0.0):
            """Each bulge: a round end on a pinched neck that starts inside the ball."""
            for x, y, d in bulges:
                out = math.atan2(y - my, x - mx)
                ux, uy = math.cos(out), math.sin(out)

                def at(along, across):
                    return (x + (ux * along - uy * across) * d * share,
                            y + (uy * along + ux * across) * d * share + up)

                edge = [at(math.cos(t), math.sin(t)) for t in
                        (math.radians(-132 + 12 * i) for i in range(23))]
                fan([at(-1.3, -0.82), at(-0.8, -0.58)] + edge + [at(-0.8, 0.58), at(-1.3, 0.82)],
                    x, y + up)

        self.canvas.clear()
        with self.canvas:
            Color(0, 0, 0, 0.3)                                 # its shadow
            Ellipse(pos=(mx - wide * 0.42, low - r * 0.16), size=(wide * 0.84, r * 0.2))
            Color(*(c * 0.72 for c in colour), 1)               # one darker rim round it all
            fan(ring, mx, my)
            drops(1.0)
            Color(*colour, 1)
            fan(shrunk(0.9, r * 0.04), mx, my + r * 0.04)
            drops(0.87, r * 0.02)
            Color(*(min(1, c + 0.12) for c in colour), 1)
            fan(shrunk(0.6, r * 0.14), mx, my + r * 0.14)
            Color(1, 1, 1, 0.55)                                # shine
            Ellipse(pos=(mx - wide * 0.25, my + (high - my) * 0.5), size=(wide * 0.16, r * 0.13))
            for x, y, d in bulges:                              # stretched skin, and a crease
                Color(*(min(1, c + 0.16) for c in colour), 0.8)
                Ellipse(pos=(x - d * 0.62, y - d * 0.4), size=(d * 1.05, d * 1.05))
                Color(1, 1, 1, 0.65)
                Ellipse(pos=(x - d * 0.45, y + d * 0.28), size=(d * 0.32, d * 0.2))
                out = math.degrees(math.atan2(x - mx, y - my))          # clockwise from up
                Color(0, 0, 0, 0.16)
                Line(circle=(x, y, d * 0.95, out + 130, out + 230), width=dp(2.5), cap="round")
            self._dents(cx, cy, r)
            if self.face:
                self._face(mx, my, r, high - low)

    def _dents(self, cx, cy, r):
        """A soft hollow under every finger."""
        for i, _start, _moved in self.blob.holds.values():
            px, py = self.blob.warp(*(v * 0.66 for v in self.blob.point(i)))
            for share in (0.21, 0.13):
                d = r * share * min(1.0, 0.4 + self.blob.grip)
                Color(0, 0, 0, 0.11)
                Ellipse(pos=(cx + px * r - d, cy + py * r - d), size=(d * 2, d * 2))

    def _face(self, x, y, r, tall):
        """Eyes shut and mouth round when it is squashed."""
        squashed = self.blob.flat
        sy = max(0.45, min(1.25, tall / (2 * r or 1)))
        Color(0.1, 0.1, 0.14, 1)
        for side in (-1, 1):
            ex, ey = x + side * r * 0.27 / math.sqrt(sy), y + r * 0.16 * sy
            if squashed > 0.17:                                 # > <
                Line(points=[ex + side * r * 0.08, ey + r * 0.08, ex - side * r * 0.04, ey,
                             ex + side * r * 0.08, ey - r * 0.08], width=dp(2.2), cap="round")
            else:
                Ellipse(pos=(ex - r * 0.07, ey - r * 0.09 * sy), size=(r * 0.14, r * 0.18 * sy))
        Color(0.95, 0.4, 0.5, 0.5)                              # cheeks
        for side in (-1, 1):
            Ellipse(pos=(x + side * r * 0.45 - r * 0.09, y - r * 0.1 * sy), size=(r * 0.18, r * 0.1))
        Color(0.1, 0.1, 0.14, 1)
        if squashed > 0.1:
            open_ = r * min(0.22, squashed * 0.5)
            Ellipse(pos=(x - open_ / 2, y - r * 0.16 * sy - open_ / 2), size=(open_, open_))
        else:
            Line(bezier=[x - r * 0.2, y - r * 0.1 * sy, x, y - r * 0.32 * sy,
                         x + r * 0.2, y - r * 0.1 * sy], width=dp(2))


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
