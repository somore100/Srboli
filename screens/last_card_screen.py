# screens/last_card_screen.py - the card game "Last Card" against bots.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.graphics import Color, Ellipse, Line, Rectangle, Triangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.widget import Widget

from core import lastcard_core as core
from core import theme
from screens.scaffold import ToolScreen

COLOURS = {"coral": (0.80, 0.33, 0.29, 1), "teal": (0.07, 0.50, 0.50, 1),
           "violet": (0.45, 0.32, 0.70, 1), "amber": (0.70, 0.48, 0.05, 1),
           None: (0.22, 0.24, 0.30, 1)}
BOT_DELAY = 1.5
CARD_W, CARD_H = dp(68), dp(92)


class CardButton(Button):
    """A card: its face, and the suit's shape so colour is not the only clue."""

    def __init__(self, card, suit=None, **kw):
        kw.setdefault("size_hint", (None, None))
        kw.setdefault("size", (CARD_W, CARD_H))
        super().__init__(font_size=sp(22 if len(card.face) < 3 else 15), bold=True,
                         background_normal="", background_disabled_normal="", **kw)
        self.card = card
        self.shape = card.suit or suit
        self.text = card.face.replace(" ", "\n")
        self.halign = "center"
        self.background_color = COLOURS[card.suit]
        self.bind(pos=self._draw, size=self._draw, disabled=self._draw)

    def _draw(self, *a):
        self.opacity = 0.45 if self.disabled else 1
        self.canvas.after.clear()
        if not self.shape:
            return
        x, y, s = self.x + dp(8), self.top - dp(20), dp(12)
        with self.canvas.after:
            Color(*(COLOURS[self.shape] if not self.card.suit else (1, 1, 1, 0.9)))
            if self.shape == "coral":
                Ellipse(pos=(x, y), size=(s, s))
            elif self.shape == "teal":
                Rectangle(pos=(x, y), size=(s, s))
            elif self.shape == "violet":
                Triangle(points=[x, y, x + s, y, x + s / 2, y + s])
            else:
                Line(points=[x + s / 2, y, x + s, y + s / 2, x + s / 2, y + s,
                             x, y + s / 2], close=True, width=dp(2))


def draw_back(x, y, w, h):
    """A card seen from behind, into the canvas in use."""
    Color(0.93, 0.93, 0.95, 1)
    Rectangle(pos=(x, y), size=(w, h))
    Color(*COLOURS[None])
    Rectangle(pos=(x + dp(2), y + dp(2)), size=(w - dp(4), h - dp(4)))
    Color(0.93, 0.93, 0.95, 0.6)
    Line(points=[x + w / 2, y + h * 0.3, x + w * 0.72, y + h / 2, x + w / 2, y + h * 0.7,
                 x + w * 0.28, y + h / 2], close=True, width=dp(1))


class Seat(BoxLayout):
    """One opponent: the name, and their cards face down, one for each held."""

    def __init__(self, **kw):
        super().__init__(orientation="vertical", **kw)
        self.count, self.active = 0, False
        self.label = Label(size_hint_y=None, height=dp(22), font_size=sp(12))
        self.fan = Widget()
        self.add_widget(self.label)
        self.add_widget(self.fan)
        self.fan.bind(pos=self._draw, size=self._draw)

    def show(self, name, count, active):
        self.count, self.active = count, active
        self.label.text = f"{name}: {count}" + ("  playing..." if active else "")
        self.label.color = theme.TEXT if active else theme.MUTED
        self.label.bold = active
        self._draw()

    def _draw(self, *a):
        f = self.fan
        f.canvas.clear()
        w, h = dp(20), dp(30)
        # the more cards, the closer they sit
        step = min(dp(13), (f.width - w - dp(4)) / max(self.count - 1, 1))
        x = f.center_x - (w + step * (self.count - 1)) / 2
        with f.canvas:
            if self.active:
                Color(*theme.ACCENT)
                Rectangle(pos=(f.x, f.y), size=(f.width, f.height))
            for i in range(self.count):
                draw_back(x + i * step, f.center_y - h / 2, w, h)


class Deck(Button):
    """The face-down pile. Pressing it draws."""

    def __init__(self, **kw):
        super().__init__(size_hint=(None, None), size=(CARD_W, CARD_H), background_normal="",
                         background_down="", background_disabled_normal="",
                         background_color=(0, 0, 0, 0), font_size=sp(13), bold=True, **kw)
        self.bind(pos=self._draw, size=self._draw)

    def _draw(self, *a):
        self.canvas.before.clear()
        with self.canvas.before:
            for off in (dp(6), dp(3), 0):
                draw_back(self.x + off, self.y + off, self.width - dp(6), self.height - dp(6))


class LastCardScreen(ToolScreen):
    title = "Last Card"

    def __init__(self, **kw):
        super().__init__(**kw)
        top = BoxLayout(size_hint_y=None, height=dp(42), spacing=theme.PAD["s"])
        self.bots = Spinner(text="3 bots", values=["1 bot", "2 bots", "3 bots"],
                            font_size=sp(13))
        self.bots.bind(text=lambda *a: self.new_game())
        top.add_widget(self.bots)
        again = Button(text="New game", font_size=sp(14))
        again.bind(on_release=lambda *a: self.new_game())
        top.add_widget(again)
        self.body.add_widget(top)

        def line(height, size, **kw):
            label = Label(size_hint_y=None, height=dp(height), font_size=sp(size),
                          halign="center", valign="middle", **kw)
            label.bind(size=lambda w, v: setattr(w, "text_size", v))
            self.body.add_widget(label)
            return label

        self.seats = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(6))
        self.body.add_widget(self.seats)
        table = BoxLayout(size_hint=(None, None), size=(CARD_W * 2 + dp(28), CARD_H),
                          spacing=dp(28), pos_hint={"center_x": 0.5})
        self.deck = Deck()
        self.deck.bind(on_release=lambda *a: self.draw_or_pass())
        self.pile = BoxLayout(size_hint=(None, None), size=(CARD_W, CARD_H))
        table.add_widget(self.deck)
        table.add_widget(self.pile)
        self.body.add_widget(table)
        self.status = line(58, 14)
        self.before = line(36, 11, color=theme.MUTED)

        scroll = ScrollView(do_scroll_x=False)
        self.hand = GridLayout(cols=4, size_hint=(None, None), spacing=dp(6))
        self.hand.bind(minimum_height=self.hand.setter("height"),
                       minimum_width=self.hand.setter("width"))
        holder = BoxLayout(size_hint_y=None)
        self.hand.bind(height=holder.setter("height"))
        holder.add_widget(Label())
        holder.add_widget(self.hand)
        holder.add_widget(Label())
        scroll.bind(width=lambda w, v: setattr(
            self.hand, "cols", max(3, int(v // (CARD_W + dp(6))))))
        scroll.add_widget(holder)
        self.body.add_widget(scroll)

        row = BoxLayout(size_hint_y=None, height=dp(52), spacing=theme.PAD["s"])
        self.draw_btn = Button(text="Draw", font_size=sp(16))
        self.draw_btn.bind(on_release=lambda *a: self.draw_or_pass())
        self.call_btn = Button(text="Last card!", font_size=sp(16))
        self.call_btn.bind(on_release=lambda *a: self.call())
        row.add_widget(self.draw_btn)
        row.add_widget(self.call_btn)
        self.body.add_widget(row)

        self.game = None
        self._bot = None
        self.new_game()

    # -- the game ------------------------------------------------------------
    def new_game(self):
        self._stop_bot()
        self.game = core.Game(int(self.bots.text[0]))
        self.history, self._shown = [], None
        self.refresh()

    def on_pre_enter(self, *a):
        self.refresh()
        self._let_bots_play()

    def on_leave(self, *a):
        self._stop_bot()

    def _stop_bot(self):
        if self._bot:
            self._bot.cancel()
            self._bot = None

    def _let_bots_play(self):
        if not self._bot and self.game.turn and not self.game.winner:
            self._bot = Clock.schedule_once(self._bot_turn, BOT_DELAY)

    def _bot_turn(self, dt):
        self._bot = None
        self.game.bot_move()
        self.refresh()
        self._let_bots_play()

    def play(self, card):
        g = self.game
        if g.turn or card not in g.playable():
            return
        if card.suit is None:
            self.ask_suit(card)
            return
        self._played(card, None)

    def _played(self, card, suit):
        if self.game.turn or card not in self.game.playable():
            return                  # a new game was started under the popup
        self.game.play(card, suit)
        self.refresh()
        self._let_bots_play()

    def ask_suit(self, card):
        grid = GridLayout(cols=2, spacing=dp(8), padding=dp(10))
        pop = Popup(title="Which suit next?", content=grid, size_hint=(0.85, None),
                    height=dp(220))
        for suit in core.SUITS:
            b = Button(text=suit.title(), font_size=sp(16), background_normal="",
                       background_color=COLOURS[suit])

            def chosen(w, suit=suit):
                pop.dismiss()
                self._played(card, suit)
            b.bind(on_release=chosen)
            grid.add_widget(b)
        pop.open()

    def draw_or_pass(self):
        g = self.game
        if g.turn or g.winner:
            return
        if g.drawn is None:
            g.draw()
        else:
            g.pass_turn()
        self.refresh()
        self._let_bots_play()

    def call(self):
        if not self.game.turn and not self.game.winner:
            self.game.called = True
            self.refresh()

    def refresh(self):
        g = self.game
        mine = g.turn == 0 and not g.winner
        if len(self.seats.children) != len(g.names) - 1:
            self.seats.clear_widgets()
            for _ in g.names[1:]:
                self.seats.add_widget(Seat())
        for i, seat in enumerate(reversed(self.seats.children), 1):
            seat.show(g.names[i], len(g.hands[i]), g.turn == i and not g.winner)
        if self._shown != g.message:        # keep the two moves before this one
            if self._shown:
                self.history = (self.history + [self._shown])[-2:]
            self._shown = g.message
        self.before.text = ("Before that: " + "\n".join(reversed(self.history))) if self.history else ""

        self.pile.clear_widgets()
        top = CardButton(g.top, suit=g.suit)
        self.pile.add_widget(top)
        if len(g.pile) != getattr(self, "_pile_size", 0):   # a new card lands
            self._pile_size = len(g.pile)
            top.background_color = [1, 1, 1, 1]
            Animation(background_color=list(COLOURS[g.top.suit]), duration=0.35).start(top)
        self.deck.text = "DRAW" if mine and g.drawn is None else ""

        if g.winner:
            self.status.text = f"[b]{g.message}[/b]\nPress New game to play again."
        elif mine and g.drawn is None:
            a = "an" if g.suit[0] in "aeiou" else "a"
            face = f"an {g.top.face}" if g.top.face[0] == "8" else f"a {g.top.face}"
            what = (f"{a} {g.suit} card, {face}, or Any" if g.top.suit
                    else f"{a} {g.suit} card or Any")
            self.status.text = (f"{g.message}\n[b]Your turn:[/b] "
                                + (f"play {what}." if g.playable() else "nothing fits, draw."))
        elif mine:
            self.status.text = f"{g.message}\n[b]Your turn:[/b] play the new card or pass."
        else:
            self.status.text = f"{g.message}\nSuit: {g.suit}."
        self.status.markup = True
        usable = g.playable() if mine else []
        self.hand.clear_widgets()
        order = sorted(g.hands[0], key=lambda c: (c.suit is None, c.suit or "", c.face))
        for card in order:
            b = CardButton(card, disabled=card not in usable)
            b.bind(on_release=lambda w: self.play(w.card))
            self.hand.add_widget(b)
        self.draw_btn.text = "Draw" if g.drawn is None else "Pass"
        self.deck.disabled = not (mine and g.drawn is None)
        self.draw_btn.disabled = not mine
        self.call_btn.disabled = not (mine and len(g.hands[0]) == 2) or g.called
        self.call_btn.text = "Called!" if g.called else "Last card!"
