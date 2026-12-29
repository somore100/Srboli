# screens/sudoku_screen.py - Sudoku: three levels, pencil notes, undo, and the game
# you left is there when you come back.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget
from kivy.core.text import Label as CoreLabel

from core import sudoku_core as core
from core import theme
from screens.scaffold import ToolScreen
from screens.settings_screen import load_settings, save_settings


class Board(Widget):
    """The 9 x 9 grid, drawn; touch chooses a cell."""

    def __init__(self, screen, **kw):
        super().__init__(**kw)
        self.screen = screen
        self.bind(pos=self.draw, size=self.draw)

    def _place(self):
        side = min(self.width, self.height)
        # not center_x: Kivy still has the old one while the width is changing
        return (self.x + (self.width - side) / 2, self.y + (self.height - side) / 2,
                side / 9)

    def cell_at(self, x, y):
        left, bottom, s = self._place()
        col, row = int((x - left) // s), int((y - bottom) // s)
        return (8 - row) * 9 + col if 0 <= col < 9 and 0 <= row < 9 else None

    def on_touch_down(self, touch):
        i = self.cell_at(*touch.pos)
        if i is None:
            return super().on_touch_down(touch)
        self.screen.choose(i)
        return True

    def _text(self, text, size, colour, cx, cy, bold=False):
        label = CoreLabel(text=text, font_size=size, bold=bold)
        label.refresh()
        w, h = label.texture.size
        Color(*colour)
        Rectangle(texture=label.texture, pos=(cx - w / 2, cy - h / 2), size=(w, h))

    def draw(self, *a):
        game, chosen = self.screen.game, self.screen.chosen
        left, bottom, s = self._place()
        self.canvas.clear()
        if not game or s <= 0:
            return
        wrong = game.conflicts()
        digit = game.values[chosen] if chosen is not None else 0
        near = set(core.peers(chosen)) if chosen is not None else set()
        with self.canvas:
            for i in range(81):
                row, col = divmod(i, 9)
                x, y = left + col * s, bottom + (8 - row) * s
                if i == chosen:
                    Color(0.20, 0.42, 0.66, 1)
                elif digit and game.values[i] == digit:
                    Color(0.16, 0.30, 0.46, 1)
                elif i in near:
                    Color(0.17, 0.19, 0.25, 1)
                else:
                    Color(0.11, 0.12, 0.16, 1)
                Rectangle(pos=(x, y), size=(s, s))
                if game.values[i]:
                    colour = ((1, 0.45, 0.42, 1) if i in wrong else theme.TEXT
                              if game.given(i) else (0.49, 0.78, 1, 1))
                    self._text(str(game.values[i]), s * 0.6, colour, x + s / 2, y + s / 2,
                               game.given(i))
                else:
                    for n in game.notes[i]:
                        r, c = divmod(n - 1, 3)
                        self._text(str(n), s * 0.27, theme.MUTED,
                                   x + s * (c + 0.5) / 3, y + s * (2.5 - r) / 3)
            for k in range(10):
                Color(*((0.75, 0.78, 0.85, 1) if k % 3 == 0 else (0.32, 0.35, 0.44, 1)))
                width = dp(1.4) if k % 3 == 0 else 1
                Line(points=[left + k * s, bottom, left + k * s, bottom + 9 * s], width=width)
                Line(points=[left, bottom + k * s, left + 9 * s, bottom + k * s], width=width)


class SudokuScreen(ToolScreen):
    title = "Sudoku"

    def __init__(self, **kw):
        super().__init__(**kw)
        self.game, self.chosen, self.noting = None, None, False

        top = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.level = Spinner(text="Easy", values=list(core.LEVELS), font_size=sp(13))
        new = Button(text="New game", font_size=sp(13))
        new.bind(on_release=lambda *a: self.new_game())
        top.add_widget(self.level)
        top.add_widget(new)
        self.body.add_widget(top)

        self.status = Label(size_hint_y=None, height=dp(24), font_size=sp(13), color=theme.MUTED)
        self.body.add_widget(self.status)
        self.board = Board(self, size_hint_y=None, height=dp(330))
        self.board.bind(width=lambda w, v: setattr(w, "height", min(v, dp(480))))
        self.body.add_widget(self.board)

        pad = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(3))
        self.digits = []
        for n in range(1, 10):
            b = Button(text=str(n), font_size=sp(20))
            b.bind(on_release=lambda w, n=n: self.enter(n))
            self.digits.append(b)
            pad.add_widget(b)
        self.body.add_widget(pad)

        tools = BoxLayout(size_hint_y=None, height=dp(40), spacing=theme.PAD["s"])
        self.notes_btn = Button(text="Notes: off", font_size=sp(13))
        self.notes_btn.bind(on_release=lambda *a: self.toggle_notes())
        tools.add_widget(self.notes_btn)
        for text, act in (("Erase", self.erase), ("Undo", self.undo), ("Hint", self.hint)):
            b = Button(text=text, font_size=sp(13))
            b.bind(on_release=lambda w, act=act: act())
            tools.add_widget(b)
        self.body.add_widget(tools)
        self.body.add_widget(Widget())                  # keeps the game at the top

    def on_pre_enter(self, *a):
        if self.game is None:
            saved = core.Game.from_dict(load_settings().get("sudoku") or {})
            if saved:
                self.game, self.level.text = saved, saved.level
                self.refresh()
            else:
                self.new_game()
        Window.bind(on_key_down=self._key)

    def on_leave(self, *a):
        Window.unbind(on_key_down=self._key)

    def new_game(self):
        self.game, self.chosen = core.Game(self.level.text), None
        self.refresh()
        self._save()

    def _save(self):
        data = load_settings()
        data["sudoku"] = self.game.to_dict()
        save_settings(data)

    def choose(self, i):
        self.chosen = i
        self.refresh()

    def toggle_notes(self):
        self.noting = not self.noting
        self.notes_btn.text = f"Notes: {'on' if self.noting else 'off'}"

    def _changed(self):
        self.refresh()
        self._save()

    def enter(self, digit):
        if self.chosen is not None and self.game.put(self.chosen, digit, self.noting):
            self._changed()

    def erase(self):
        if self.chosen is not None:
            self.game.erase(self.chosen)
            self._changed()

    def undo(self):
        self.game.undo()
        self._changed()

    def hint(self):
        i = self.game.hint(self.chosen)
        if i is not None:
            self.chosen = i
            self._changed()

    def refresh(self):
        g = self.game
        for n, b in enumerate(self.digits, 1):
            b.disabled = g.won or g.left(n) == 0 and self.chosen is None
            b.color = theme.TEXT if g.left(n) else theme.MUTED
        self.status.text = ("Solved!" if g.won else
                            f"{g.level}: {g.values.count(0)} to fill")
        self.status.color = (0.45, 0.85, 0.5, 1) if g.won else theme.MUTED
        self.board.draw()

    def _key(self, window, key, scancode, codepoint, modifiers):
        if self.manager and self.manager.current != self.name:
            return False
        if codepoint and codepoint in "123456789":
            self.enter(int(codepoint))
        elif codepoint == "n":
            self.toggle_notes()
        elif key in (8, 127):
            self.erase()
        elif key in (273, 274, 275, 276):
            i = 40 if self.chosen is None else self.chosen
            r, c = divmod(i, 9)
            r = (r + {273: -1, 274: 1}.get(key, 0)) % 9
            c = (c + {275: 1, 276: -1}.get(key, 0)) % 9
            self.choose(r * 9 + c)
        else:
            return False
        return True
