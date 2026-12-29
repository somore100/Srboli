# core/words_core.py - the three word games (Kivy-free).
# core/words/dictionary.txt: every accepted English word of 3 to 6 letters, from Grady
# Ward's Moby lexicon (public domain). common.txt: everyday words, the ones asked for.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import random
from collections import Counter

_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "words")
_cache = {}

HIT, NEAR, MISS = 2, 1, 0


def _load(name):
    if name not in _cache:
        with open(os.path.join(_FOLDER, name), encoding="ascii") as f:
            _cache[name] = tuple(f.read().split())
    return _cache[name]


def common():
    return _load("common.txt")


def is_word(word):
    if "set" not in _cache:
        _cache["set"] = set(_load("dictionary.txt")) | set(common())
    return word in _cache["set"]


def score(guess, answer):
    """One mark per letter. A letter is marked NEAR only as often as it is left over."""
    marks = [HIT if g == a else MISS for g, a in zip(guess, answer)]
    spare = Counter(a for g, a in zip(guess, answer) if g != a)
    for i, g in enumerate(guess):
        if marks[i] == MISS and spare[g] > 0:
            marks[i] = NEAR
            spare[g] -= 1
    return marks


class Guess:
    """Find a hidden 5-letter word in 6 tries."""
    TRIES, SIZE = 6, 5

    def __init__(self, rng=random, answer=None):
        self.answer = answer or rng.choice([w for w in common() if len(w) == self.SIZE])
        self.rows = []          # [(word, marks)]
        self.letters = {}       # letter -> best mark so far

    @property
    def won(self):
        return bool(self.rows) and self.rows[-1][0] == self.answer

    @property
    def over(self):
        return self.won or len(self.rows) >= self.TRIES

    def guess(self, word):
        """'' when taken, else why not."""
        if self.over:
            return "This game is over."
        if len(word) != self.SIZE:
            return f"{self.SIZE} letters, please."
        if not is_word(word):
            return "Not in the word list."
        marks = score(word, self.answer)
        self.rows.append((word, marks))
        for letter, mark in zip(word, marks):
            self.letters[letter] = max(mark, self.letters.get(letter, MISS))
        return ""


def _fits(word, have):
    return all(n <= have[c] for c, n in Counter(word).items())


class Letters:
    """Make words from six letters."""

    def __init__(self, rng=random, base=None):
        everyday = common()
        sixes = [w for w in everyday if len(w) == 6]
        for _ in range(60):
            self.base = base or rng.choice(sixes)
            have = Counter(self.base)
            self.targets = sorted((w for w in everyday if _fits(w, have)),
                                  key=lambda w: (len(w), w))
            if base or 10 <= len(self.targets) <= 35:
                break
        self.letters = list(self.base)
        rng.shuffle(self.letters)
        self.found, self.extra = set(), set()

    @property
    def over(self):
        return len(self.found) == len(self.targets)

    def shuffle(self, rng=random):
        rng.shuffle(self.letters)

    def guess(self, word):
        """(ok, what to say)."""
        if len(word) < 3:
            return False, "3 letters or more."
        if not _fits(word, Counter(self.base)):
            return False, "Only the letters shown."
        if word in self.found or word in self.extra:
            return False, "Found already."
        if word in self.targets:
            self.found.add(word)
            return True, "All of them!" if self.over else "Yes!"
        if is_word(word):
            self.extra.add(word)
            return True, "A bonus word."
        return False, "Not in the word list."


class Hangman:
    """Guess the word a letter at a time; six wrong letters end it."""
    LIVES = 6

    def __init__(self, rng=random, answer=None):
        self.answer = answer or rng.choice([w for w in common() if len(w) >= 4])
        self.tried = set()

    @property
    def wrong(self):
        return sorted(self.tried - set(self.answer))

    @property
    def lives(self):
        return self.LIVES - len(self.wrong)

    @property
    def won(self):
        return set(self.answer) <= self.tried

    @property
    def over(self):
        return self.won or self.lives <= 0

    def shown(self):
        return " ".join(c if c in self.tried or self.over else "_" for c in self.answer)

    def guess(self, letter):
        if not self.over and len(letter) == 1 and letter.isalpha():
            self.tried.add(letter)
