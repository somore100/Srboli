# screens/word_games_screen.py - three word games: Guess the word, Letter builder, Hangman.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from core import theme
from core import words_core as core
from screens.scaffold import ToolScreen

MODES = (("guess", "Guess"), ("letters", "Letters"), ("hangman", "Hangman"))
PLAIN = (0.22, 0.24, 0.30, 1)
MARKS = {core.HIT: (0.10, 0.55, 0.45, 1), core.NEAR: (0.72, 0.45, 0.10, 1),
         core.MISS: (0.12, 0.13, 0.16, 1)}
ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm")


def _button(text, act, colour=PLAIN, size=14, **kw):
    b = Button(text=text, font_size=sp(size), background_normal="",
               background_disabled_normal="", background_color=colour, **kw)
    b.bind(on_release=lambda *a: act())
    return b


def _label(text="", height=28, size=14, **kw):
    lab = Label(text=text, size_hint_y=None, height=dp(height), font_size=sp(size),
                halign="center", valign="middle", **kw)
    lab.bind(size=lambda w, v: setattr(w, "text_size", v))
    return lab


class Balloons(Widget):
    """Hangman's lives: a balloon pops for every wrong letter."""
    COLOURS = ((0.85, 0.34, 0.30), (0.95, 0.65, 0.15), (0.20, 0.65, 0.40),
               (0.20, 0.60, 0.80), (0.55, 0.40, 0.80), (0.90, 0.40, 0.65))

    def __init__(self, **kw):
        super().__init__(**kw)
        self.lives = core.Hangman.LIVES
        self.bind(pos=self.draw, size=self.draw)

    def draw(self, *a):
        self.canvas.clear()
        step = self.width / len(self.COLOURS)
        w = min(step * 0.7, dp(46))
        h = w * 1.25
        with self.canvas:
            for i, colour in enumerate(self.COLOURS):
                cx, cy = self.x + step * (i + 0.5), self.center_y + dp(12)
                if i < self.lives:
                    Color(*colour, 1)
                    Ellipse(pos=(cx - w / 2, cy - h / 2), size=(w, h))
                    Color(1, 1, 1, 0.35)
                    Ellipse(pos=(cx - w / 4, cy + h / 12), size=(w / 5, h / 4))
                    Color(0.6, 0.6, 0.65, 1)
                    Line(points=[cx, cy - h / 2, cx - dp(3), cy - h / 2 - dp(14),
                                 cx + dp(2), cy - h / 2 - dp(26)], width=1)
                else:                               # popped: a few scraps
                    Color(*colour, 0.45)
                    for dx, dy in ((-1, 1), (1, 1), (-1, -1), (1, -1)):
                        Line(points=[cx + dx * w / 8, cy + dy * w / 8,
                                     cx + dx * w / 3, cy + dy * w / 3], width=dp(1.4))


class WordGamesScreen(ToolScreen):
    title = "Word Games"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.mode, self.typed, self.games, self.said = "guess", "", {}, ""
        self.wins = {m: 0 for m, _n in MODES}
        bar = BoxLayout(size_hint_y=None, height=dp(38), spacing=theme.PAD["s"])
        self.tabs = {}
        for mode, name in MODES:
            self.tabs[mode] = _button(name, lambda m=mode: self.show(m))
            bar.add_widget(self.tabs[mode])
        self.body.add_widget(bar)
        self.area = BoxLayout(orientation="vertical", size_hint_y=None, spacing=theme.PAD["s"])
        self.area.bind(minimum_height=self.area.setter("height"))
        self.body.add_widget(self.area)
        self.body.add_widget(Widget())                  # keeps the game at the top
        self.show("guess")

    def on_pre_enter(self, *a):
        Window.bind(on_key_down=self._key)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._key)

    # ------------------------------------------------------------------ shared
    def game(self):
        if self.mode not in self.games:
            self.games[self.mode] = {"guess": core.Guess, "letters": core.Letters,
                                     "hangman": core.Hangman}[self.mode]()
        return self.games[self.mode]

    def show(self, mode):
        self.mode, self.typed, self.said = mode, "", ""
        for m, b in self.tabs.items():
            b.background_color = theme.ACCENT if m == mode else PLAIN
        self.draw()

    def new_game(self):
        self.games.pop(self.mode, None)
        self.typed, self.said = "", ""
        self.draw()

    def draw(self):
        self.area.clear_widgets()
        getattr(self, "_" + self.mode)(self.game())
        won = f"   Won: {self.wins[self.mode]}" if self.wins[self.mode] else ""
        self.area.add_widget(_button("New game" + won, self.new_game,
                                     size_hint_y=None, height=dp(40)))

    def type(self, letter):
        g = self.game()
        if g.over:
            return
        if self.mode == "hangman":
            was = g.over
            g.guess(letter)
            self._finished(g, was)
        elif len(self.typed) < (g.SIZE if self.mode == "guess" else 6):
            if self.mode == "letters" and (self.typed + letter).count(letter) \
                    > g.letters.count(letter):
                return
            self.typed += letter
            self.said = ""
        self.draw()

    def back(self):
        self.typed, self.said = self.typed[:-1], ""
        self.draw()

    def enter(self):
        g = self.game()
        if self.mode == "guess" and not g.over:
            self.said = g.guess(self.typed)
            if not self.said:
                self.typed = ""
                self._finished(g, False)
        elif self.mode == "letters" and self.typed:
            was = g.over
            ok, self.said = g.guess(self.typed)
            self.typed = ""
            self._finished(g, was)
        self.draw()

    def _finished(self, game, was):
        if not was and game.over and getattr(game, "won", True):
            self.wins[self.mode] += 1

    def _keyboard(self, colour_of, used=lambda c: False, enter=True):
        for i, row in enumerate(ROWS):
            line = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(3))
            if i == 2 and enter:
                line.add_widget(_button("Enter", self.enter, size=12, size_hint_x=1.6))
            for c in row:
                b = _button(c.upper(), lambda c=c: self.type(c), colour_of(c), 16)
                b.disabled = used(c) or self.game().over
                line.add_widget(b)
            if i == 2 and enter:
                line.add_widget(_button("Del", self.back, size=12, size_hint_x=1.6))
            self.area.add_widget(line)

    def _tile(self, text, colour, **kw):
        return _button(text.upper(), lambda: None, colour, 22, **kw)

    # ------------------------------------------------------------------- guess
    def _guess(self, g):
        if g.won:
            said = f"Got it in {len(g.rows)}!"
        elif g.over:
            said = f"The word was {g.answer.upper()}."
        else:
            said = self.said or f"Guess the {g.SIZE}-letter word. Try {len(g.rows) + 1} of {g.TRIES}."
        self.area.add_widget(_label(said))
        grid = GridLayout(cols=g.SIZE, size_hint=(None, None), spacing=dp(4),
                          size=(dp(48) * 5 + dp(16), dp(48) * g.TRIES + dp(20)),
                          pos_hint={"center_x": 0.5})
        for row in range(g.TRIES):
            if row < len(g.rows):
                word, marks = g.rows[row]
            else:
                word, marks = (self.typed if row == len(g.rows) else ""), None
            for i in range(g.SIZE):
                grid.add_widget(self._tile(word[i] if i < len(word) else "",
                                           MARKS[marks[i]] if marks else PLAIN))
        self.area.add_widget(grid)
        self._keyboard(lambda c: MARKS[g.letters[c]] if c in g.letters else PLAIN)

    # ----------------------------------------------------------------- letters
    def _letters(self, g):
        self.area.add_widget(_label(
            f"{len(g.found)} of {len(g.targets)} words"
            + (f", {len(g.extra)} bonus" if g.extra else "")))
        for size in sorted({len(w) for w in g.targets}):
            words = [w.upper() if w in g.found else "-" * size
                     for w in g.targets if len(w) == size]
            text = "   ".join(words)
            lab = Label(text=text, size_hint_y=None, font_size=sp(14), halign="center",
                        color=theme.TEXT)
            lab.bind(width=lambda w, v: setattr(w, "text_size", (v, None)),
                     texture_size=lambda w, v: setattr(w, "height", v[1] + dp(6)))
            self.area.add_widget(lab)
        self.area.add_widget(_label(self.typed.upper() or self.said, 40, 22))
        tiles = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(4))
        left = list(self.typed)
        for c in g.letters:
            used = c in left
            if used:
                left.remove(c)
            b = _button(c.upper(), lambda c=c: self.type(c), PLAIN, 22)
            b.disabled = used or g.over
            tiles.add_widget(b)
        self.area.add_widget(tiles)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=theme.PAD["s"])
        row.add_widget(_button("Enter", self.enter, theme.ACCENT))
        row.add_widget(_button("Del", self.back))
        row.add_widget(_button("Shuffle", lambda: (g.shuffle(), self.draw())))
        self.area.add_widget(row)

    # ----------------------------------------------------------------- hangman
    def _hangman(self, g):
        if g.won:
            said = "Saved them!"
        elif g.over:
            said = f"All popped. The word was {g.answer.upper()}."
        else:
            said = f"Balloons left: {g.lives}"
        self.area.add_widget(_label(said))
        balloons = Balloons(size_hint_y=None, height=dp(110))
        balloons.lives = g.lives
        self.area.add_widget(balloons)
        self.area.add_widget(_label(g.shown().upper(), 48, 28))
        self._keyboard(lambda c: PLAIN if c not in g.tried else
                       MARKS[core.HIT] if c in g.answer else MARKS[core.MISS],
                       used=lambda c: c in g.tried, enter=False)

    def _key(self, window, key, scancode, codepoint, modifiers):
        if self.manager and self.manager.current != self.name:
            return False
        if codepoint and len(codepoint) == 1 and "a" <= codepoint.lower() <= "z" \
                and not {"ctrl", "meta", "alt"} & set(modifiers):
            self.type(codepoint.lower())
        elif key in (13, 271):
            self.enter()
        elif key == 8:
            self.back()
        else:
            return False
        return True
