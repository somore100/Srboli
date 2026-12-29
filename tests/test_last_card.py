# tests/test_last_card.py - python3 tests/test_last_card.py (the screen needs a display)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import lastcard_core as L

assert len(L.deck()) == 108

# bots play each other (the person's seat too) to the end, with no card lost
for seed in range(200):
    g = L.Game(1 + seed % 3, random.Random(seed))
    for _ in range(3000):
        if g.winner:
            break
        if g.turn:
            g.bot_move()
        elif g.playable():
            card = g.playable()[0]
            g.called = True
            g.play(card, g.favourite_suit(0) if card.suit is None else None)
        elif g.drawn is None:
            g.draw()
        else:
            g.pass_turn()
        assert sorted(map(str, g.draw_pile + g.pile + sum(g.hands, []))) == sorted(map(str, L.deck()))
    assert g.winner, seed


def table(hand, top=L.Card("coral", "5"), bots=3):
    g = L.Game(bots, random.Random(1))
    g.hands[0], g.pile, g.suit = list(hand), [top], top.suit
    return g


other = L.Card("teal", "1")
g = table([L.Card("coral", "9"), other, L.Card("teal", "5"), L.Card(None, L.ANY)])
assert other not in g.playable() and len(g.playable()) == 3
try:
    g.play(other)
    raise AssertionError("a card that does not fit was played")
except ValueError:
    pass

# forgetting to call costs two cards; calling does not
for called, left in ((False, 3), (True, 1)):
    g = table([L.Card("coral", "9"), other])
    g.called = called
    g.play(L.Card("coral", "9"))
    assert len(g.hands[0]) == left

g = table([L.Card("coral", L.PLUS2), other, other])
g.play(L.Card("coral", L.PLUS2))
assert len(g.hands[1]) == 9 and g.turn == 2

g = table([L.Card("coral", L.TURN), other, other], bots=1)
g.play(L.Card("coral", L.TURN))
assert g.turn == 0                  # two players: it comes straight back

if os.environ.get("DISPLAY"):
    from screens.last_card_screen import LastCardScreen

    sc = LastCardScreen(name="last_card")
    assert len(sc.hand.children) == 7
    sc.draw_or_pass()
    assert len(sc.hand.children) == 8 and sc.draw_btn.text == "Pass"
    sc.draw_or_pass()
    assert sc.game.turn == 1 and sc.draw_btn.disabled and sc._bot
    sc.on_leave()
    assert sc._bot is None
    sc.bots.text = "1 bot"
    assert len(sc.game.names) == 2

print("last card OK")
