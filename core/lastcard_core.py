# core/lastcard_core.py - "Last Card": a shedding game for you and up to three bots.
# No Kivy.
#
# Four suits, each with its own shape. Play a card of the same suit or the same
# face as the one on the pile; "Any" cards go on anything and name the next suit.
# Call "Last card!" before you play your second to last one, or draw two.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import random
from collections import namedtuple

SUITS = ("coral", "teal", "violet", "amber")
SKIP, TURN, PLUS2, ANY, ANY4 = "Skip", "Turn", "+2", "Any", "Any +4"
HAND = 7

# suit is None on the "Any" cards; face is "0".."9" or one of the names above
Card = namedtuple("Card", "suit face")


def deck():
    cards = []
    for suit in SUITS:
        cards.append(Card(suit, "0"))
        for face in [str(n) for n in range(1, 10)] + [SKIP, TURN, PLUS2]:
            cards += [Card(suit, face)] * 2
    return cards + [Card(None, ANY), Card(None, ANY4)] * 4


def name(card):
    return f"{card.suit} {card.face}" if card.suit else card.face


class Game:
    """Player 0 is the person, the rest are bots."""

    def __init__(self, bots=3, rng=None):
        self.rng = rng or random.Random()
        self.names = ["You"] + [f"Bot {i}" for i in range(1, max(1, min(3, bots)) + 1)]
        self.draw_pile = deck()
        self.rng.shuffle(self.draw_pile)
        self.hands = [[self.draw_pile.pop() for _ in range(HAND)] for _ in self.names]
        # a number first, so the opening turn has no special case
        first = next(i for i, c in enumerate(self.draw_pile) if c.face.isdigit())
        self.pile = [self.draw_pile.pop(first)]
        self.suit = self.pile[0].suit
        self.turn, self.direction = 0, 1
        self.drawn = None           # the card just drawn, the only one playable then
        self.called = False         # "Last card!" for this turn
        self.winner = None
        self.message = "New game."

    @property
    def top(self):
        return self.pile[-1]

    def fits(self, card):
        return card.suit is None or card.suit == self.suit or card.face == self.top.face

    def playable(self):
        hand = self.hands[self.turn]
        if self.drawn is not None:
            return [self.drawn] if self.fits(self.drawn) else []
        return [c for c in hand if self.fits(c)]

    def _take(self, player, count):
        got = []
        for _ in range(count):
            if not self.draw_pile:
                self.draw_pile, self.pile = self.pile[:-1], self.pile[-1:]
                self.rng.shuffle(self.draw_pile)
            if not self.draw_pile:
                break               # every card is in somebody's hand
            got.append(self.draw_pile.pop())
        self.hands[player] += got
        return got

    def _next(self, steps=1):
        self.turn = (self.turn + self.direction * steps) % len(self.names)
        self.drawn, self.called = None, False

    def draw(self):
        """One card per turn. It can then be played if it fits, else pass."""
        if self.winner or self.drawn is not None:
            return None
        got = self._take(self.turn, 1)
        if not got:
            self.message = "No cards left to draw."
            self._next()
            return None
        self.drawn = got[0]
        self.message = f"{self.names[self.turn]} drew a card."
        return got[0]

    def pass_turn(self):
        if self.winner or self.drawn is None:
            return
        self.message = f"{self.names[self.turn]} drew and passed."
        self._next()

    def play(self, card, suit=None):
        if self.winner or card not in self.playable():
            raise ValueError("That card can't be played now.")
        if card.suit is None and suit not in SUITS:
            raise ValueError("Name a suit.")
        who = self.turn
        hand = self.hands[who]
        hand.remove(card)
        self.pile.append(card)
        self.suit = card.suit or suit
        text = f"{self.names[who]} played {name(card)}."
        if not hand:
            self.winner = self.names[who]
            self.message = "You win!" if who == 0 else f"{self.winner} wins."
            return
        if len(hand) == 1:
            if who or self.called:
                text += " Last card!"
            else:
                self._take(who, 2)
                text += " You didn't call \"Last card!\": draw 2."
        steps = 1
        after = (who + self.direction) % len(self.names)
        if card.face == SKIP:
            steps = 2
        elif card.face == TURN:
            self.direction *= -1
            if len(self.names) == 2:
                steps = 2           # with two players it is a skip
        elif card.face in (PLUS2, ANY4):
            count = 2 if card.face == PLUS2 else 4
            self._take(after, count)
            steps = 2
            text += f" {self.names[after]} draws {count}."
        if card.suit is None:
            text += f" The suit is now {suit}."
        self.message = text
        self._next(steps)

    def favourite_suit(self, player):
        counts = [sum(c.suit == s for c in self.hands[player]) for s in SUITS]
        return SUITS[counts.index(max(counts))]

    def bot_move(self):
        """One whole turn for the bot whose turn it is."""
        if self.winner or self.turn == 0:
            return
        drew = False
        if not self.playable():
            drew = self.draw() is not None
            if self.drawn is None:
                return              # nothing to draw: the turn has moved on
        choices = self.playable()
        if not choices:
            self.pass_turn()
            return
        suits = [c.suit for c in self.hands[self.turn]]

        def worth(card):
            if card.suit is None:           # kept for when nothing else fits
                return -1
            return suits.count(card.suit) + (2 if not card.face.isdigit() else 0)

        best = max(choices, key=worth)
        self.play(best, self.favourite_suit(self.turn) if best.suit is None else None)
        if drew:
            self.message = "Drew one first. " + self.message
