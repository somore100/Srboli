# tests/test_word_games.py - the word games and Sudoku (the screens need a display)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")

from core import sudoku_core as S                  # noqa: E402
from core import words_core as W                   # noqa: E402

assert all(W.is_word(w) for w in W.common()) and len(W.common()) > 4000
assert W.score("lolly", "hello") == [W.MISS, W.NEAR, W.HIT, W.HIT, W.MISS]
assert W.score("eerie", "there") == [W.NEAR, W.MISS, W.NEAR, W.MISS, W.HIT]

g = W.Guess(answer="house")
assert g.guess("zzzzz") and g.guess("cat") and not g.rows
assert g.guess("mouse") == "" and not g.over
assert g.guess("house") == "" and g.won and g.over and g.guess("mouse")

for seed in range(40):
    made = W.Letters(random.Random(seed))
    assert len(made.base) == 6 and made.base in made.targets and sorted(made.letters) == sorted(made.base)
    assert 10 <= len(made.targets) <= 35, (made.base, len(made.targets))
made = W.Letters(random.Random(1), base="planet")
assert made.guess("plan")[0] and not made.guess("plan")[0] and not made.guess("zoo")[0]
assert not made.guess("an")[0]
for word in made.targets:
    made.guess(word)
assert made.over

h = W.Hangman(answer="tree")
for c in "abcdfg":
    h.guess(c)
assert h.over and not h.won and h.lives == 0 and h.shown() == "t r e e"
h = W.Hangman(answer="tree")
for c in "tre":
    h.guess(c)
assert h.won

for level, clues in S.LEVELS.items():
    for seed in range(3):
        game = S.Game(level, random.Random(seed))
        assert S.solve(game.puzzle, 2) == [game.solution], (level, seed)
        assert clues <= sum(map(bool, game.puzzle)) <= clues + 6, (level, sum(map(bool, game.puzzle)))
game = S.Game("Easy", random.Random(5))
free = [i for i in range(81) if not game.puzzle[i]]
a = free[0]
b = next(i for i in free[1:] if i in S.peers(a))
d = game.solution[a]
assert game.put(b, d, note=True) and d in game.notes[b]
assert game.put(a, d) and d not in game.notes[b]
game.undo()
assert not game.values[a] and d in game.notes[b]
assert not game.put(next(i for i in range(81) if game.puzzle[i]), 1)
assert S.Game.from_dict(game.to_dict()).values == game.values and S.Game.from_dict({}) is None
while not game.won:
    assert game.hint() is not None
print("game engines OK")

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("game screens: skipped (needs a display)")
    sys.exit(0)
os.environ["KIVY_NO_ARGS"] = "1"
from kivy.core.window import Window                # noqa: E402
from screens.sudoku_screen import SudokuScreen     # noqa: E402
from screens.word_games_screen import WordGamesScreen   # noqa: E402

words = WordGamesScreen(name="word_games")
words.games["guess"] = W.Guess(answer="house")
for c in "house":
    words.type(c)
words.enter()
assert words.game().won and words.wins["guess"] == 1
words.show("letters")
words.games["letters"] = W.Letters(base="planet")
words.draw()
for c in "plan":
    words.type(c)
words.type("p")                                    # only one p among the letters
assert words.typed == "plan"
words.enter()
assert "plan" in words.game().found
words.show("hangman")
words.games["hangman"] = W.Hangman(answer="tree")
for c in "tre":
    words.type(c)
assert words.game().won and words.wins["hangman"] == 1
words.new_game()
assert not words.game().tried

screen = SudokuScreen(name="sudoku")
screen.on_pre_enter()
cell = screen.game.puzzle.index(0)
screen.choose(cell)
screen.enter(screen.game.solution[cell])
again = SudokuScreen(name="sudoku")
again.on_pre_enter()
assert again.game.values == screen.game.values      # it is still there
screen.on_leave()
again.on_leave()
print("game screens OK")
sys.stdout.flush()
os._exit(0)
