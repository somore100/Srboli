# core/board_core.py - Case Board: cards joined by strings, styles, starting layouts,
# undo and saving (Kivy-free).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Places are in board units (about one dp on screen), x to the right and y UP.
A card's x, y is its centre."""
import json
import math
import os
import uuid

from core.jsonio import read_json, write_json_atomic

# kind -> (name on the Add button, width, height)
KINDS = {
    "note": ("Note", 150, 110),
    "person": ("Person", 120, 150),
    "photo": ("Photo", 160, 160),
    "tag": ("Tag", 120, 56),
    "clipping": ("Clipping", 200, 140),
}
MAX_TITLE, MAX_TEXT = 60, 400
UNDO_STEPS = 60
AREA = (1200, 800)          # the board itself; it grows when cards need more room
AREA_MARGIN, AREA_STEP = 120, 100
STRING_PARTS = 10           # straight pieces a hanging string is drawn with

# string colours a link can have; "" follows the board's style
COLOURS = {"": None, "red": (0.72, 0.13, 0.12), "blue": (0.16, 0.42, 0.85),
           "green": (0.15, 0.56, 0.30), "yellow": (0.93, 0.72, 0.10),
           "black": (0.10, 0.10, 0.11), "white": (0.95, 0.95, 0.93)}

# every colour is (r, g, b); "grid" None = no grid, "speck" None = no cork grain.
# "edge" is the rim of the board, "room" what is around it.
STYLES = {
    "cork": {"label": "Cork board", "back": (0.79, 0.56, 0.36), "speck": (0.70, 0.47, 0.29),
             "grid": None, "paper": (0.95, 0.94, 0.90),
             "ink": (0.16, 0.14, 0.13), "faint": (0.62, 0.60, 0.57),
             "tag": (0.96, 0.92, 0.80), "tag_ink": (0.72, 0.10, 0.08),
             "string": (0.62, 0.09, 0.08), "pin": (0.80, 0.14, 0.12),
             "note": (1.0, 0.90, 0.48), "edge": (0.43, 0.26, 0.13), "room": (0.13, 0.10, 0.08)},
    "blueprint": {"label": "Blueprint", "back": (0.07, 0.24, 0.46), "speck": None,
                  "grid": (0.18, 0.38, 0.62), "paper": (0.10, 0.31, 0.57),
                  "ink": (0.93, 0.96, 1.0), "faint": (0.55, 0.72, 0.92),
                  "tag": (0.10, 0.31, 0.57), "tag_ink": (1.0, 0.86, 0.40),
                  "string": (0.90, 0.95, 1.0), "pin": (1.0, 0.86, 0.40),
                  "note": (0.12, 0.36, 0.64), "edge": (0.04, 0.14, 0.29), "room": (0.02, 0.05, 0.11)},
    "whiteboard": {"label": "Whiteboard", "back": (0.96, 0.97, 0.97), "speck": None,
                   "grid": None, "paper": (1.0, 0.95, 0.62),
                   "ink": (0.13, 0.15, 0.20), "faint": (0.58, 0.56, 0.40),
                   "tag": (0.80, 0.91, 1.0), "tag_ink": (0.10, 0.30, 0.62),
                   "string": (0.16, 0.22, 0.34), "pin": (0.20, 0.45, 0.85),
                   "note": (1.0, 0.93, 0.55), "edge": (0.68, 0.71, 0.75), "room": (0.24, 0.26, 0.29)},
    "neon": {"label": "Dark neon", "back": (0.05, 0.05, 0.09), "speck": None,
             "grid": (0.11, 0.11, 0.20), "paper": (0.11, 0.12, 0.19),
             "ink": (0.90, 0.94, 1.0), "faint": (0.45, 0.50, 0.68),
             "tag": (0.18, 0.08, 0.22), "tag_ink": (1.0, 0.45, 0.85),
             "string": (0.10, 0.92, 0.82), "pin": (1.0, 0.30, 0.72),
             "note": (0.16, 0.13, 0.28), "edge": (0.20, 0.10, 0.34), "room": (0.01, 0.01, 0.02)},
}
DEFAULT_STYLE = "cork"

# key -> (label, style, [(kind, x, y, title, text)], [(from, to, label)])
PRESETS = {
    "blank": ("Blank board", "cork", [], []),
    "case": ("Detective case", "cork", [
        ("person", 0, 0, "Unknown", ""),
        ("person", -230, 90, "Witness", ""),
        ("person", 230, 90, "Suspect", ""),
        ("clipping", -200, -140, "BREAKING NEWS", "What happened, and when."),
        ("note", 200, -200, "Clue", "What was found, and where."),
        ("tag", 50, 140, "3:15 am", ""),
    ], [(1, 0, "saw?"), (2, 0, ""), (3, 0, ""), (4, 2, "belongs to?"), (5, 0, "")]),
    "plan": ("Project plan", "blueprint", [
        ("note", -360, 0, "Idea", "What is it for?"),
        ("note", -130, 0, "Plan", "Steps, and who does them"),
        ("note", 100, 80, "Build", ""),
        ("note", 100, -80, "Test", ""),
        ("note", 330, 0, "Release", ""),
        ("tag", 450, 90, "due date", ""),
    ], [(0, 1, ""), (1, 2, ""), (1, 3, ""), (2, 4, ""), (3, 4, ""), (5, 4, "")]),
    "family": ("Family tree", "whiteboard", [
        ("person", -90, 190, "Grandparent", ""),
        ("person", 90, 190, "Grandparent", ""),
        ("person", 0, -10, "Parent", ""),
        ("person", 200, -10, "Parent", ""),
        ("person", 100, -210, "Child", ""),
    ], [(0, 2, ""), (1, 2, ""), (2, 4, ""), (3, 4, "")]),
    "mind": ("Mind map", "neon", [
        ("note", 0, 0, "Main idea", ""),
        ("note", -220, 120, "Branch", ""),
        ("note", 220, 120, "Branch", ""),
        ("note", -220, -120, "Branch", ""),
        ("note", 220, -120, "Branch", ""),
    ], [(0, 1, ""), (0, 2, ""), (0, 3, ""), (0, 4, "")]),
}


def _short(value, limit):
    return str(value or "")[:limit]


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) and abs(number) < 1e6 else 0.0


class Board:
    """One board: cards in drawing order (last on top) and the strings between them."""

    def __init__(self, name="Board", style=DEFAULT_STYLE):
        self.id = uuid.uuid4().hex[:10]
        self.name = name
        self.style = style if style in STYLES else DEFAULT_STYLE
        self.cards = []
        self.links = []
        self._undo = []

    @classmethod
    def from_preset(cls, key, name=None):
        label, style, cards, links = PRESETS.get(key) or PRESETS["blank"]
        board = cls(name or label, style)
        made = [board._new(kind, x, y, title, text) for kind, x, y, title, text in cards]
        board.links = [{"a": made[a]["id"], "b": made[b]["id"], "label": label_, "colour": ""}
                       for a, b, label_ in links]
        return board

    def card(self, card_id):
        return next((c for c in self.cards if c["id"] == card_id), None)

    def _new(self, kind, x, y, title="", text="", image=""):
        card = {"id": uuid.uuid4().hex[:10], "kind": kind if kind in KINDS else "note",
                "x": _number(x), "y": _number(y), "title": _short(title, MAX_TITLE),
                "text": _short(text, MAX_TEXT), "image": str(image or "")}
        self.cards.append(card)
        return card

    # ── changes (each one can be undone)
    def remember(self):
        state = json.dumps([self.cards, self.links])
        if not self._undo or self._undo[-1] != state:
            self._undo.append(state)
            del self._undo[:-UNDO_STEPS]

    def undo(self):
        now = json.dumps([self.cards, self.links])
        while self._undo:
            state = self._undo.pop()
            if state != now:                        # a touch that moved nothing
                self.cards, self.links = json.loads(state)
                return True
        return False

    def add(self, kind, x, y, title="", text="", image=""):
        self.remember()
        return self._new(kind, x, y, title, text, image)

    def edit(self, card_id, **changes):
        card = self.card(card_id)
        if card:
            self.remember()
            for key, limit in (("title", MAX_TITLE), ("text", MAX_TEXT), ("image", 500)):
                if key in changes:
                    card[key] = _short(changes[key], limit)
        return card

    def move(self, card_id, x, y):
        """No undo step here: call remember() once, before the drag starts."""
        card = self.card(card_id)
        if card:
            card["x"], card["y"] = _number(x), _number(y)

    def raise_card(self, card_id):
        card = self.card(card_id)
        if card:
            self.cards.remove(card)
            self.cards.append(card)

    def remove(self, card_id):
        card = self.card(card_id)
        if not card:
            return False
        self.remember()
        self.cards.remove(card)
        self.links = [k for k in self.links if card_id not in (k["a"], k["b"])]
        return True

    def find_link(self, a, b):
        return next((k for k in self.links if {k["a"], k["b"]} == {a, b}), None)

    def link(self, a, b):
        """A string between two cards; the one already there if they have one."""
        if a == b or not self.card(a) or not self.card(b):
            return None
        found = self.find_link(a, b)
        if found:
            return found
        self.remember()
        self.links.append({"a": a, "b": b, "label": "", "colour": ""})
        return self.links[-1]

    def edit_link(self, a, b, label=None, colour=None):
        link = self.find_link(a, b)
        if link:
            self.remember()
            if label is not None:
                link["label"] = _short(label, MAX_TITLE)
            if colour is not None and colour in COLOURS:
                link["colour"] = colour
        return link

    def unlink(self, a, b):
        link = self.find_link(a, b)
        if not link:
            return False
        self.remember()
        self.links.remove(link)
        return True

    # ── where things are
    @staticmethod
    def pin(card):
        """Where the strings are tied: near the top of the card."""
        return card["x"], card["y"] + KINDS[card["kind"]][2] / 2 - 9

    def card_at(self, x, y):
        for card in reversed(self.cards):
            _name, w, h = KINDS[card["kind"]]
            if abs(x - card["x"]) <= w / 2 and abs(y - card["y"]) <= h / 2:
                return card
        return None

    def string_points(self, link):
        """The string of a link from pin to pin, sagging a little: [(x, y), ...]."""
        (ax, ay), (bx, by) = self.pin(self.card(link["a"])), self.pin(self.card(link["b"]))
        sag = min(22.0, math.hypot(bx - ax, by - ay) * 0.05)
        points = []
        for i in range(STRING_PARTS + 1):
            t = i / STRING_PARTS
            points.append((ax + (bx - ax) * t, ay + (by - ay) * t - sag * 4 * t * (1 - t)))
        return points

    def link_at(self, x, y, reach=10):
        best, best_distance = None, reach
        for link in self.links:
            points = self.string_points(link)
            for (ax, ay), (bx, by) in zip(points, points[1:]):
                dx, dy = bx - ax, by - ay
                along = dx * dx + dy * dy
                t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / along)) if along else 0.0
                distance = math.hypot(x - ax - t * dx, y - ay - t * dy)
                if distance <= best_distance:
                    best, best_distance = link, distance
        return best

    def area(self):
        """(left, bottom, right, top) of the board: its usual size, larger only where
        cards need it."""
        wide, high = AREA[0] / 2, AREA[1] / 2
        left, bottom, right, top = -wide, -high, wide, high
        if self.cards:
            l, b, r, t = self.bounds(AREA_MARGIN)
            left = min(left, math.floor(l / AREA_STEP) * AREA_STEP)
            bottom = min(bottom, math.floor(b / AREA_STEP) * AREA_STEP)
            right = max(right, math.ceil(r / AREA_STEP) * AREA_STEP)
            top = max(top, math.ceil(t / AREA_STEP) * AREA_STEP)
        return left, bottom, right, top

    def bounds(self, margin=40):
        """(left, bottom, right, top) around every card."""
        if not self.cards:
            return -300.0, -200.0, 300.0, 200.0
        sizes = [(c["x"], c["y"], KINDS[c["kind"]][1] / 2, KINDS[c["kind"]][2] / 2)
                 for c in self.cards]
        return (min(x - w for x, y, w, h in sizes) - margin,
                min(y - h for x, y, w, h in sizes) - margin,
                max(x + w for x, y, w, h in sizes) + margin,
                max(y + h for x, y, w, h in sizes) + margin)

    # ── saving
    def to_dict(self):
        return {"id": self.id, "name": self.name, "style": self.style,
                "cards": self.cards, "links": self.links}

    @classmethod
    def from_dict(cls, data):
        """A board from what was saved; damaged parts are left out."""
        if not isinstance(data, dict):
            return None
        board = cls(_short(data.get("name"), MAX_TITLE) or "Board", str(data.get("style")))
        board.id = str(data.get("id") or board.id)
        seen = set()
        for c in data.get("cards") or []:
            if not isinstance(c, dict) or str(c.get("id")) in seen:
                continue
            card = board._new(str(c.get("kind")), c.get("x"), c.get("y"), c.get("title"),
                              c.get("text"), c.get("image"))
            card["id"] = str(c.get("id") or card["id"])
            seen.add(card["id"])
        for k in data.get("links") or []:
            if (isinstance(k, dict) and k.get("a") in seen and k.get("b") in seen
                    and k["a"] != k["b"] and not board.find_link(k["a"], k["b"])):
                colour = k.get("colour") if k.get("colour") in COLOURS else ""
                board.links.append({"a": k["a"], "b": k["b"], "colour": colour,
                                    "label": _short(k.get("label"), MAX_TITLE)})
        return board


class Store:
    """All boards, in <folder>/boards.json; their pictures go in <folder>/photos."""

    def __init__(self, folder):
        self.folder = folder
        self.path = os.path.join(folder, "boards.json")
        data = read_json(self.path, {}) or {}
        data = data if isinstance(data, dict) else {}
        self.boards = [b for b in map(Board.from_dict, data.get("boards") or []) if b]
        self.current = next((b for b in self.boards if b.id == data.get("current")), None)
        if self.current is None:
            self.current = self.boards[0] if self.boards else self.new("case")

    def names(self):
        return [b.name for b in self.boards]

    def _free_name(self, wanted, skip=None):
        taken = {b.name for b in self.boards if b is not skip}
        name, n = wanted, 2
        while name in taken:
            name, n = f"{wanted} {n}", n + 1
        return name

    def new(self, preset="blank"):
        board = Board.from_preset(preset)
        board.name = self._free_name(board.name)
        self.boards.append(board)
        self.current = board
        return board

    def open(self, name):
        board = next((b for b in self.boards if b.name == name), None)
        if board:
            self.current = board
        return board

    def rename(self, name):
        name = " ".join(str(name or "").split())[:MAX_TITLE]
        if name:
            self.current.name = self._free_name(name, skip=self.current)

    def delete(self):
        self.boards.remove(self.current)
        if self.boards:
            self.current = self.boards[-1]
        else:
            self.new("blank")

    def save(self):
        write_json_atomic(self.path, {"current": self.current.id,
                                      "boards": [b.to_dict() for b in self.boards]})
