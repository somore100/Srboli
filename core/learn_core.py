# core/learn_core.py - "Learn" engine: import an AI-written course (JSON),
# run lessons, keep XP / streak / per-lesson progress. No Kivy in here.
#
# Files, both under app_data.subdir("learn"):
#   plans/<plan_id>.json   the imported courses, normalized
#   progress.json          {"xp", "streak", "last_day", "plans": {id: {...}}}
#
# Course format (what the AI is asked to produce, see PROMPT):
#   {"title", "topic", "level", "description",
#    "units": [{"title", "lessons": [{"title", "intro",
#       "items": [ {"type": "choice"|"multi"|"type"|"tf"|"info", ...} ]}]}]}
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import hashlib
import json
import os
import re
import math
import unicodedata
import time

import app_data
from core.jsonio import read_json, write_json_atomic
from core.json_repair import loads_tolerant

LEARN_DIR = "learn"
PROGRESS_FILE = "progress.json"
ITEM_TYPES = ("choice", "multi", "type", "tf", "info", "order", "match")
XP_PER_CORRECT = 10
XP_LESSON_BONUS = 20

PROMPT = """\
You are a course author. Make a step-by-step course that teaches: {topic}
My level: {level}. Reply with ONLY one JSON object (no markdown fences, no
commentary) in exactly this shape:

{{
  "title": "Course title",
  "topic": "{topic}",
  "level": "{level}",
  "description": "One or two sentences.",
  "units": [
    {{
      "title": "Unit title",
      "lessons": [
        {{
          "title": "Lesson title",
          "intro": "The idea in 3-5 SHORT bullet lines. Each line starts with '- ' and is one sentence.",
          "items": [
            {{"type": "info", "text": "- One more small point or a worked example.\\n- Max 4 short bullet lines."}},
            {{"type": "info", "text": "- What the picture shows.",
              "diagram": {{"kind": "flow", "nodes": ["Idea", "Step", "Result"]}}}},
            {{"type": "choice", "q": "Question?", "options": ["A", "B", "C"],
              "answer": 1, "explain": "Why B is right.",
              "if_wrong": [{{"type": "info", "text": "- The idea again, another way."}},
                           {{"type": "tf", "q": "An easier check.", "answer": true}}]}},
            {{"type": "multi", "q": "Pick all that apply", "options": ["A", "B", "C"],
              "answer": [0, 2], "explain": "..."}},
            {{"type": "tf", "q": "A statement.", "answer": true, "explain": "..."}},
            {{"type": "type", "q": "What does print(2+3) show?",
              "answer": ["5"], "explain": "..."}},
            {{"type": "order", "q": "Put the words in order: our brothers and sisters",
              "answer": ["nasi", "bratje", "in", "sestre"], "extra": ["jezik"], "explain": "..."}},
            {{"type": "match", "q": "Match each word to its meaning",
              "pairs": [["dog", "pes"], ["cat", "macka"], ["bird", "ptic"]], "explain": "..."}}
          ]
        }}
      ]
    }}
  ]
}}

Rules: "answer" for choice is the 0-based index of the right option; for multi
a list of indexes; for tf true/false; for type a list of accepted answers
(short, lowercase-insensitive); for order a list of words in the correct order
("extra" is an optional list of wrong words to mix in; use order for translations and
word or step sequences); for match 2-6 "pairs" [left, right] (terms and meanings,
words and translations, causes and effects - every left and right different). Every lesson needs an "intro" and 4-8 items
with at least 3 questions. Never write a wall of text: explain in short bullet
lines, and alternate "info" items with questions so no more than 4 lines are
shown before a question. Keep every option under about 60 characters. {size_rule}
Questions must be answerable from the intro and earlier lessons.
Any item may have a "diagram" when a picture helps: {{"kind": "flow", "nodes": [...]}} (2-6
boxes joined by arrows: steps, cause and effect), {{"kind": "bars", "labels": [...], "values":
[...]}} (compare amounts), {{"kind": "table", "rows": [["head", "head"], ["a", "b"]]}} (2-6 rows,
2-4 columns) or {{"kind": "numberline", "min": 0, "max": 10, "marks": [3, 7]}}. Keep labels short.
For the 1-3 trickiest questions of a lesson add "if_wrong": 1-3 small items (an "info"
that explains it another way, then an easier question) shown ONLY to a learner who got
it wrong, before the lesson goes on. Other questions leave "if_wrong" out.
Every "explain" is 1-3 short lines: why the right answer is right AND why the most
tempting wrong answer is wrong, so a learner who missed it understands the mistake.
"""

MODES = ("lesson", "course", "general", "map")
AUTO = "auto"            # a choice for the prompt only: the AI picks one of MODES
MODE_LABELS = {"lesson": "Single lesson", "course": "Course (many lessons)",
               "general": "General practice",
               "map": "Knowledge map",
               AUTO: "Let the AI choose"}
SIZE_RULES = {
    "course": "3-6 units, 3-6 lessons each, easy to hard.",
    "lesson": 'Exactly ONE unit with exactly ONE lesson (it can have up to 12 items). Add "mode": "lesson".',
    "general": ('Add "mode": "general". One or two units; each lesson is an independent '
                "practice set on one sub-topic (6-10 items), in any order, with no "
                "dependence on earlier sets."),
    "map": ('Add "mode": "map". This is a knowledge map, not a straight line: units are '
            'categories (2-4) and lessons are connected ideas (6-14 in all). Give every '
            'lesson "requires": a list of the exact titles of the lessons that unlock it. '
            'Start with 1-3 introductions with "requires": [], then branch into more '
            'specialised lessons; a lesson may require two. No circles.'),
}


def chunk_text(text, limit=260):
    """Split a long explanation into screen-sized pieces: at blank lines first, then
    (for a long paragraph) into groups of whole sentences or bullet lines under `limit`."""
    import re
    out = []
    for para in re.split(r"\n\s*\n", (text or "").strip()):
        para = para.strip()
        if not para:
            continue
        if len(para) <= limit:
            out.append(para)
            continue
        parts = para.split("\n") if "\n" in para else re.split(r"(?<=[.!?])\s+", para)
        cur = ""
        for part in parts:
            joiner = "\n" if "\n" in para else " "
            if cur and len(cur) + len(part) + 1 > limit:
                out.append(cur)
                cur = part
            else:
                cur = f"{cur}{joiner}{part}" if cur else part
        if cur:
            out.append(cur)
    return out


# added after the prompts (not .format()ed, so braces are written once)
INTERACTIVE_RULES = """
Make some items interactive where it really helps understanding (at most 1-2 per lesson):
- on an "info" item, "reveal": [{"label": "Tap: what is x?", "text": "- The answer."}] (2-6 cards
  the learner taps open);
- on a "diagram" of kind flow, bars or table, "animate": true (it builds up one step per tap);
- on an "info" item, "slider": {"expr": "a*x^2", "var": "a", "min": -3, "max": 3, "start": 1,
  "x": [-5, 5]} - a live graph of y = expr that changes as the learner drags the value of var.
  Only x and that one other letter; use + - * / ^ sqrt() and brackets.
"""


SIZE_RULES[AUTO] = (
    "Choose the shape that teaches this topic best, say which in \"mode\", and follow its rule. "
    "\"lesson\": " + SIZE_RULES["lesson"].split(" Add ")[0] + " \"course\": " + SIZE_RULES["course"]
    + " \"general\": independent practice sets in any order, 6-10 items each. \"map\": categories "
    "(2-4) of connected ideas (6-14 lessons), every lesson with \"requires\": the exact titles of "
    "the lessons that unlock it.")


# how far a course goes. "normal" leaves the size rule of the shape as it is
DEPTH_LABELS = {"basic": "Depth: just the basics", "normal": "Depth: normal",
                "deep": "Depth: deep", "long": "Depth: very long and complete"}
COURSE_SIZES = {"basic": "2-3 units, 2-4 lessons each, easy to hard.",
                "deep": "6-9 units, 4-6 lessons each, easy to hard.",
                "long": "10-15 units, 5-8 lessons each, from the very start to advanced."}
DEPTH_RULES = {
    "basic": "Depth: only the essentials a newcomer needs; leave out details and exceptions.",
    "deep": "Depth: go well past the basics: why things work, edge cases, common mistakes, "
            "and questions that make the learner apply ideas, not just recall them.",
    "long": "Depth: be exhaustive. Cover every important part of the topic up to an advanced "
            "level, with why things work, edge cases, common mistakes and practice that "
            "combines earlier ideas. Length is wanted. If it cannot all fit in one reply, write "
            "fewer complete units rather than cutting the JSON off.",
}
DEPTH_TOKENS = {"basic": 8000, "normal": 8000, "deep": 16000, "long": 16000}


def size_rule(mode, depth="normal"):
    size = SIZE_RULES.get(mode, SIZE_RULES["course"])
    if depth in DEPTH_RULES:
        if size == SIZE_RULES["course"]:
            size = COURSE_SIZES[depth]
        size += " " + DEPTH_RULES[depth]
    return size


def build_prompt(topic, level="beginner", mode="course", depth="normal"):
    size = size_rule(mode, depth)
    topic = (topic or "").strip() or "<your topic>"
    level = (level or "").strip() or "beginner"
    return PROMPT.format(topic=topic, level=level,
                         size_rule=size) + INTERACTIVE_RULES


def ai_course(topic, level="beginner", cfg=None, mode="course", depth="normal"):
    """Ask the AI set up in Settings for a whole course. Returns (plan,
    warnings); nothing is saved. Raises core.ai_core.AIError."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    if not (topic or "").strip():
        raise ai_core.AIError("Say what you want to learn.")
    text = ai_core.chat("You write courses. Reply with ONLY the JSON object asked for.",
                        build_prompt(topic, level, mode, depth), cfg,
                        timeout=max(cfg["timeout"], 900 if depth in ("deep", "long") else 400),
                        max_tokens=DEPTH_TOKENS.get(depth, 8000),
                        tool="learn")
    try:
        return parse_plan(text)
    except ValueError as e:
        raise ai_core.AIError(
            f"The model's course wasn't usable ({e}). Small models often "
            f"can't do this: try a bigger one, or use the copy-and-paste way.")


# ---- lesson by lesson ------------------------------------------------------
# One reply holds only so much, and a small model stops early: asked for a course in one
# go it writes a handful of thin lessons. Planning the titles first and then asking for
# one lesson at a time gets all of them, and shows how far it is.
OUTLINE_PROMPT = """\
Plan a course that teaches: {topic}
My level: {level}. Do NOT write the lessons yet, only the plan. Reply with ONLY one JSON
object (no markdown fences, no commentary):
{{"title": "Course title", "description": "One or two sentences.", "mode": "{mode}",
  "units": [{{"title": "Unit title",
             "lessons": [{{"title": "Lesson title", "covers": "what it teaches, one line",
                          "requires": []}}]}}]}}
Size: {size}
Cover the whole topic: its foundations, its main areas and techniques (each important one
gets its own lesson), how it is used, and its limits. "requires" only matters for a
knowledge map: the exact titles of lessons that must come first. Lesson titles all differ.
"""


def outline(data):
    """[(unit title, lesson title, covers, requires)] from a planning reply."""
    out, seen = [], set()
    for u in (data or {}).get("units") or []:
        if not isinstance(u, dict):
            continue
        for l in u.get("lessons") or []:
            title = _s(l.get("title") if isinstance(l, dict) else l)
            if not title or _title_key(title) in seen or len(out) >= 120:
                continue
            seen.add(_title_key(title))
            l = l if isinstance(l, dict) else {}
            needs = l.get("requires")
            out.append((_s(u.get("title")) or "Unit", title, _s(l.get("covers")),
                        needs if isinstance(needs, list) else []))
    return out


def ai_course_staged(topic, level="beginner", cfg=None, mode="course", depth="normal",
                     progress=lambda done, total, title: None, cancelled=lambda: False,
                     chat=None):
    """Like ai_course, one lesson per request. Stopping (or losing the connection) keeps
    the lessons already written."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    chat = chat or ai_core.chat
    if not (topic or "").strip():
        raise ai_core.AIError("Say what you want to learn.")

    def ask(prompt, tokens):
        return chat("You write courses. Reply with ONLY the JSON object asked for.", prompt, cfg,
                    timeout=max(cfg["timeout"], 600), max_tokens=tokens, tool="learn")

    progress(0, 0, "Planning the course")
    shape = mode if mode in ("course", "general", "map") else "course"
    size = size_rule(mode if mode != AUTO else "course", depth).split(" Add ")[0]
    if shape == "map":
        size = "2-4 categories and 8-20 connected lessons."
    plan_data = _extract_json(ask(OUTLINE_PROMPT.format(topic=topic.strip(), level=level,
                                                        mode=shape, size=size), 4000))
    wanted = outline(plan_data)
    if not wanted:
        raise ai_core.AIError("The model didn't send a usable course plan. Try a bigger model.")
    titles = "; ".join(t for _u, t, _c, _r in wanted)[:2000]
    units, written, stopped = [], 0, ""
    for i, (unit, title, covers, needs) in enumerate(wanted):
        if cancelled():
            stopped = "Stopped early"
            break
        progress(i + 1, len(wanted), title)
        prompt = build_prompt(f"{topic.strip()} - the lesson: {title}", level, "lesson", depth) + (
            f"\nThis is one lesson of a course. Teach: {covers or title}. The whole course has these "
            f"lessons, so do not repeat what belongs to the others: {titles}")
        lesson = None
        try:
            for _try in range(2):                   # small models slip: ask once more
                if _try and cancelled():            # the lesson in hand is finished
                    break
                reply = ask(prompt, 4000)
                try:
                    parse_plan(reply)
                    lesson = _extract_json(reply)["units"][0]["lessons"][0]
                    break
                except (ValueError, KeyError, IndexError, TypeError):
                    lesson = None
        except ai_core.AIError as e:
            if not written:
                raise
            stopped = f"Stopped at '{title}': {e}"
            break
        if lesson is None:
            continue
        lesson = dict(lesson, title=title)
        lesson.pop("requires", None)
        if shape == "map" and needs:
            lesson["requires"] = needs
        if not units or units[-1]["title"] != unit:
            units.append({"title": unit, "lessons": []})
        units[-1]["lessons"].append(lesson)
        written += 1
    if not written:
        raise ai_core.AIError("No lesson came out usable. Try a bigger model.")
    plan, warnings = parse_plan(json.dumps({
        "title": _s(plan_data.get("title")) or topic.strip(), "topic": topic.strip(),
        "level": level, "description": _s(plan_data.get("description")),
        "mode": shape, "units": units}))
    if written < len(wanted):
        warnings.insert(0, f"{stopped or 'Some lessons were unusable'}: {written} of "
                           f"{len(wanted)} lessons were written.")
    return plan, warnings


# ---- changing a saved course (expand, edit) --------------------------------
EXPAND_PROMPT = """\
I am studying: {topic} (level: {level}). My course "{title}" already has:

{outline}

Write {units} NEW unit(s) of {lessons} lessons each that CONTINUE this course: harder or
wider material, nothing repeated. Reply with ONLY one JSON object (no fences, no
commentary):
{{"units": [
  {{"title": "Unit title", "lessons": [
    {{"title": "Lesson title",
      "intro": "The idea in 3-5 SHORT bullet lines. Each starts with '- '.",
      "items": [
        {{"type": "info", "text": "- A small point or worked example."}},
        {{"type": "choice", "q": "Question?", "options": ["A", "B", "C"], "answer": 1, "explain": "Why."}},
        {{"type": "multi", "q": "Pick all", "options": ["A", "B", "C"], "answer": [0, 2], "explain": "..."}},
        {{"type": "tf", "q": "Statement.", "answer": true, "explain": "..."}},
        {{"type": "type", "q": "Short answer?", "answer": ["x"], "explain": "..."}},
        {{"type": "order", "q": "Put the steps in order", "answer": ["first", "then", "last"], "extra": [], "explain": "..."}},
        {{"type": "match", "q": "Match the pairs", "pairs": [["term", "meaning"], ["term 2", "meaning 2"]], "explain": "..."}}
      ]}}
  ]}}
]}}
Rules: choice "answer" is the 0-based option index; multi a list of indexes; tf true/false;
type a list of short accepted answers; match 2-6 [left, right] pairs. Each lesson has 4-8 items with at least 3 questions.
Never write a wall of text; keep every option under about 60 characters. Every "explain"
says why the right answer is right and why the tempting wrong answer is wrong.
"""


def plan_outline(plan):
    out = []
    for ui, u in enumerate(plan.get("units", []), 1):
        out.append(f"Unit {ui}: {u['title']}")
        out += [f"  - {l['title']}" for l in u["lessons"]]
    return "\n".join(out)


GROW_RULES = """
This course is a knowledge map. New lessons branch off what is there: give each one
"requires": [exact titles of existing or new lessons that unlock it], going from general to
specialised, with no circles. A unit is a category: reuse an existing unit title to put
lessons in that category.
"""


def grows_as_map(plan):
    """A single lesson or a map branches; a course gets more units in a line."""
    return plan.get("mode") in ("map", "lesson")


def build_expand_prompt(plan, units=1, lessons=3):
    units = max(1, min(int(units), 5))
    lessons = max(1, min(int(lessons), 8))
    return EXPAND_PROMPT.format(topic=plan.get("topic") or plan.get("title", ""),
                                level=plan.get("level") or "beginner",
                                title=plan.get("title", ""), outline=plan_outline(plan),
                                units=units, lessons=lessons) + (
        GROW_RULES if grows_as_map(plan) else "") + INTERACTIVE_RULES


def merge_units(plan, text):
    """Add the units in an AI reply to a copy of `plan` (same id, so progress is kept).
    Units whose title is already there are skipped. Returns (new_plan, units_added, warnings).
    Raises ValueError when nothing new came back."""
    import copy
    titles = [l["title"] for u in plan["units"] for l in u["lessons"]]
    parsed, warns = parse_plan(text, known=titles if grows_as_map(plan) else ())
    # a map, or a single lesson whose reply branches off it
    branching = plan.get("mode") == "map" or (grows_as_map(plan) and any(
        "requires" in l for u in parsed["units"] for l in u["lessons"]))
    new = copy.deepcopy(plan)
    have = {_title_key(u["title"]): u for u in new["units"]}
    old = {_title_key(t) for t in titles}
    added = 0
    for unit in parsed["units"]:
        into = have.get(_title_key(unit["title"]))
        if into is None:
            new["units"].append(unit)
            added += 1
        elif branching:             # at the end, so progress keeps its place
            fresh = [l for l in unit["lessons"] if _title_key(l["title"]) not in old]
            into["lessons"] += fresh
            added += bool(fresh)
    if not added:
        raise ValueError("Nothing new in that reply: it only repeats what the course has.")
    if branching:
        new["mode"] = "map"
    elif new.get("mode") == "lesson":
        new["mode"] = "course"
    return new, added, warns


def ai_expand(plan, units=1, lessons=3, cfg=None):
    """Ask the configured AI for more units. Returns (new_plan, added, warnings); nothing saved."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    text = ai_core.chat("You write courses. Reply with ONLY the JSON object asked for.",
                        build_expand_prompt(plan, units, lessons), cfg,
                        timeout=max(cfg["timeout"], 400), max_tokens=8000,
                        tool="learn")
    try:
        return merge_units(plan, text)
    except ValueError as e:
        raise ai_core.AIError(f"The model's units weren't usable ({e}). Try again, or use the copy-and-paste way.")


# ---- improve: the AI sends only what it changes ------------------------------
IMPROVE_PROMPT = """\
This is my course "{title}" (topic: {topic}, level: {level}). Every lesson has a number
like "2.3" (unit.lesson) and every item in it has a number starting at 1.

{listing}

My wish: {wish}

Do NOT send the course back. Reply with ONLY one JSON object listing just your changes (no
fences, no commentary):
{{"changes": [
  {{"lesson": "1.2", "item": 3, "replace": {{ ...the whole new item... }}}},
  {{"lesson": "1.2", "after": 4, "add": {{ ...a new item... }}}}
]}}
"item" is the number of the item you replace; "after" is the item number your new item goes
behind (0 = at the start of the lesson). Items look like the ones listed above. Keep the right
answers correct, keep it short, and change only what my wish asks for.
"""

DEFAULT_WISH = "Make some lessons more interactive."
MAX_CHANGES = 80


def build_improve_prompt(plan, wish=""):
    lines = []
    for ui, u in enumerate(plan.get("units", []), 1):
        for li, les in enumerate(u["lessons"], 1):
            lines.append(f"Lesson {ui}.{li}: {les['title']}")
            lines += [f"  {n}. {json.dumps(it, ensure_ascii=False, separators=(',', ':'))}"
                      for n, it in enumerate(les["items"], 1)]
    return IMPROVE_PROMPT.format(title=plan.get("title", ""), topic=plan.get("topic") or plan.get("title", ""),
                                 level=plan.get("level") or "beginner", listing="\n".join(lines),
                                 wish=(wish or "").strip() or DEFAULT_WISH) + INTERACTIVE_RULES


def apply_changes(plan, text):
    """Apply an AI's {"changes": [...]} reply to a copy of `plan` (same id, so progress stays).
    Item numbers mean the numbers in the prompt, however many changes there are. Nothing is
    deleted. Returns (new_plan, changed_count, [(ui, li)] lessons touched, warnings)."""
    import copy
    data = _extract_json(text)
    changes = data.get("changes") if isinstance(data, dict) else None
    if not isinstance(changes, list) or not changes:
        raise ValueError('The reply has no "changes" list. Ask the AI to reply with only the changes.')
    warns, per = [], {}
    for n, ch in enumerate(changes[:MAX_CHANGES], 1):
        where = f"change {n}"
        try:
            ui, li = (int(x) - 1 for x in str(ch["lesson"]).split("."))
            if ui < 0 or li < 0:
                raise ValueError
            items = plan["units"][ui]["lessons"][li]["items"]
        except (KeyError, TypeError, ValueError, IndexError):
            warns.append(f"{where}: there is no such lesson")
            continue
        adding = "add" in ch
        at = ch.get("after" if adding else "item")
        if not isinstance(at, int) or isinstance(at, bool) or not (0 if adding else 1) <= at <= len(items):
            warns.append(f"{where}: there is no such item")
            continue
        item = _norm_item(ch.get("add" if adding else "replace"), where, warns)
        if not item:
            continue
        rep_, add_ = per.setdefault((ui, li), ({}, {}))
        if adding:
            add_.setdefault(at, []).append(item)
        else:
            rep_[at] = item
    if not per:
        raise ValueError("None of the changes could be used.\n" + "\n".join(warns[:4]))
    new = copy.deepcopy(plan)
    count = 0
    for (ui, li), (rep_, add_) in per.items():
        lesson = new["units"][ui]["lessons"][li]
        out = list(add_.get(0, []))
        for i, it in enumerate(lesson["items"], 1):
            out.append(rep_.get(i, it))
            out += add_.get(i, [])
        count += len(rep_) + sum(len(v) for v in add_.values())
        lesson["items"] = out
    return new, count, sorted(per), warns


def forget_changed_resume(st, pid, lessons):
    """A half-finished run of a lesson that was just changed holds the old items: drop it."""
    r = get_resume(st, pid)
    if r and (r.get("kind") != "lesson" or (r.get("ui"), r.get("li")) in set(lessons)):
        clear_resume(st, pid)
        return True
    return False


def ai_improve(plan, wish="", cfg=None):
    """Ask the configured AI for changes. Returns apply_changes(); nothing saved."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    text = ai_core.chat("You edit courses. Reply with ONLY the JSON object asked for.",
                        build_improve_prompt(plan, wish), cfg,
                        timeout=max(cfg["timeout"], 400), max_tokens=8000, tool="learn")
    try:
        return apply_changes(plan, text)
    except ValueError as e:
        raise ai_core.AIError(f"The model's changes weren't usable ({e}). Try again, or use the "
                              "copy-and-paste way.")


def plan_to_text(plan):
    """The course as editable JSON (without its internal id)."""
    return json.dumps({k: v for k, v in plan.items() if k != "id"}, ensure_ascii=False, indent=1)


def replace_plan(old, text):
    """Read edited course JSON; the result keeps `old`'s id so progress stays attached.
    Returns (plan, warnings). Raises ValueError."""
    plan, warns = parse_plan(text)
    plan["id"] = old["id"]
    return plan, warns


# ---- parsing / validation ------------------------------------------------
def _extract_json(text):
    """Accept raw JSON, or JSON wrapped in ``` fences / chatter, with the usual
    chatbot slips (curly quotes, trailing commas) repaired."""
    return loads_tolerant(text, openers=("{",))[0]


def _s(v, default=""):
    return v.strip() if isinstance(v, str) else default


def _words(v):
    """A list of words from a list of strings or one sentence."""
    if isinstance(v, str):
        v = v.split()
    if not isinstance(v, list):
        return []
    return [str(w).strip() for w in v if isinstance(w, (str, int, float)) and str(w).strip()]


def word_bank(item, rng=None):
    """The shuffled words to tap for an 'order' item: the answer's words plus the extras,
    never left in the right order."""
    import random
    rng = rng or random
    words = list(item["answer"]) + list(item.get("extra") or [])
    for _ in range(10):
        rng.shuffle(words)
        if words[:len(item["answer"])] != item["answer"] or len(words) < 3:
            break
    return words


def _pairs(raw):
    """[[left, right], ...] from a list of pairs / {"left": .., "right": ..} objects / a dict."""
    if isinstance(raw, dict):
        raw = list(raw.items())
    out = []
    for p in raw if isinstance(raw, list) else []:
        if isinstance(p, dict):
            p = (p.get("left", p.get("a")), p.get("right", p.get("b")))
        if isinstance(p, (list, tuple)) and len(p) == 2:
            a, b = (_s(str(x)) if isinstance(x, (str, int, float)) and not isinstance(x, bool)
                    else "" for x in p)
            if a and b:
                out.append([a, b])
    return out


def match_rights(item, rng=None):
    """The right-hand column of a match item, shuffled (never left in the answer order)."""
    import random
    rng = rng or random
    rights = [b for _a, b in item["pairs"]]
    out = list(rights)
    for _ in range(10):
        rng.shuffle(out)
        if out != rights:
            break
    return out


MAX_BRANCH = 3


def norm_reveal(raw):
    """Tap-to-open cards: [{"label", "text"}], 2-6 of them, or None."""
    out = []
    for c in raw if isinstance(raw, list) else []:
        if isinstance(c, dict):
            label, text = _s(c.get("label"))[:60], _s(c.get("text"))[:600]
            if label and text:
                out.append({"label": label, "text": text})
    return out[:6] if len(out) >= 2 else None


def eval_graph(node, values):
    """y for a parsed expression (core.math_steps_core.parse_expr) with letters from `values`.
    None where it has no real value."""
    k = node[0]
    try:
        if k == "num":
            return float(node[1])
        if k == "var":
            return float(values[node[1]])
        a = eval_graph(node[1], values)
        if a is None:
            return None
        if k == "neg":
            return -a
        if k == "sqrt":
            return math.sqrt(a) if a >= 0 else None
        b = eval_graph(node[2], values)
        if b is None:
            return None
        if k == "add":
            return a + b
        if k == "sub":
            return a - b
        if k == "mul":
            return a * b
        if k == "div":
            return a / b if b != 0 else None
        if k == "pow":
            if abs(b) > 20:
                return None
            r = a ** b
            return r if isinstance(r, float) and abs(r) < 1e12 else None
    except (KeyError, OverflowError, ZeroDivisionError, ValueError):
        return None
    return None


def norm_slider(raw):
    """A live graph y = expr with one adjustable letter, or None."""
    if not isinstance(raw, dict):
        return None
    from core import math_steps_core as ms
    expr = _s(raw.get("expr"))[:60]
    if expr.lower().replace(" ", "").startswith("y="):
        expr = expr.split("=", 1)[1].strip()
    var = _s(raw.get("var")) or "a"
    lo, hi = _num(raw.get("min")), _num(raw.get("max"))
    xs = raw.get("x")
    x0, x1 = (_num(xs[0]), _num(xs[1])) if isinstance(xs, list) and len(xs) == 2 else (-5.0, 5.0)
    if (not expr or len(var) != 1 or not var.isalpha() or var in ("x", "y")
            or lo is None or hi is None or not lo < hi or x0 is None or x1 is None or not x0 < x1):
        return None
    try:
        if not ms.ast_vars(ms.parse_expr(expr)) <= {"x", var}:
            return None
    except (ms.MathError, RecursionError):
        return None
    start = _num(raw.get("start"))
    start = lo if start is None else min(hi, max(lo, start))
    return {"expr": expr, "var": var, "min": lo, "max": hi, "start": start, "x": [x0, x1]}
DIAGRAM_KINDS = ("flow", "bars", "table", "numberline")


def _num(v):
    if isinstance(v, bool):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f and abs(f) != float("inf") else None


def norm_diagram(d):
    """A checked, size-limited diagram for an item, or None (a broken diagram is just left out).
    "animate": true makes it build up one step per tap."""
    out = _norm_diagram(d)
    if out and d.get("animate") is True and out["kind"] in ("flow", "bars", "table"):
        out["animate"] = True
    return out


def _norm_diagram(d):
    if not isinstance(d, dict):
        return None
    kind = _s(d.get("kind") or d.get("type")).lower()
    cut = lambda v: str(v).strip()[:24]
    if kind == "flow":
        nodes = [cut(n) for n in (d.get("nodes") or [])
                 if isinstance(n, (str, int, float)) and str(n).strip()]
        return {"kind": "flow", "nodes": nodes[:6]} if len(nodes) >= 2 else None
    if kind == "bars":
        labels, values = d.get("labels") or [], d.get("values") or []
        pairs = [(cut(l), _num(v)) for l, v in zip(labels, values)]
        pairs = [(l, v) for l, v in pairs if l and v is not None][:8]
        if len(pairs) < 2:
            return None
        return {"kind": "bars", "labels": [l for l, _v in pairs], "values": [v for _l, v in pairs]}
    if kind == "table":
        rows = [[cut(c) for c in r[:4]] for r in (d.get("rows") or [])
                if isinstance(r, list) and len(r) >= 2][:6]
        if len(rows) < 2:
            return None
        width = max(len(r) for r in rows)
        return {"kind": "table", "rows": [r + [""] * (width - len(r)) for r in rows]}
    if kind == "numberline":
        lo, hi = _num(d.get("min")), _num(d.get("max"))
        if lo is None or hi is None or hi <= lo:
            return None
        marks = [m for m in (_num(x) for x in (d.get("marks") or [])) if m is not None and lo <= m <= hi]
        return {"kind": "numberline", "min": lo, "max": hi, "marks": marks[:8]}
    return None


def _norm_branch(raw, where, errors):
    """The extra-help path of a question ('if_wrong'): a few info / question items,
    without their own branches."""
    out = []
    for i, sub in enumerate(raw if isinstance(raw, list) else [], 1):
        if isinstance(sub, dict):
            sub = {k: v for k, v in sub.items() if k != "if_wrong"}
        n = _norm_item(sub, f"{where} if_wrong {i}", errors)
        if n:
            out.append(n)
        if len(out) >= MAX_BRANCH:
            break
    return out


def branch_steps(item):
    """The steps to insert after a wrong answer (marked as extra help, not scored)."""
    return [dict(b, _first=False, _branch=True) for b in item.get("if_wrong") or []]


def _norm_item(it, where, errors):
    if not isinstance(it, dict):
        errors.append(f"{where}: item is not an object")
        return None
    t = _s(it.get("type")).lower()
    if t == "fill":
        t = "type"
    if t not in ITEM_TYPES:
        errors.append(f"{where}: unknown type {it.get('type')!r}")
        return None
    if t == "info":
        text = _s(it.get("text")) or _s(it.get("q"))
        if not text:
            errors.append(f"{where}: info item has no text")
            return None
        out = {"type": "info", "text": text}
        for key, fn in (("diagram", norm_diagram), ("reveal", norm_reveal), ("slider", norm_slider)):
            val = fn(it.get(key))
            if val:
                out[key] = val
        return out
    q = _s(it.get("q")) or _s(it.get("question"))
    if not q:
        errors.append(f"{where}: question text missing")
        return None
    out = {"type": t, "q": q, "explain": _s(it.get("explain"))}
    branch = _norm_branch(it.get("if_wrong"), where, errors)
    if branch:
        out["if_wrong"] = branch
    dg = norm_diagram(it.get("diagram"))
    if dg:
        out["diagram"] = dg
    if t in ("choice", "multi"):
        opts = it.get("options")
        if not (isinstance(opts, list) and 2 <= len(opts) <= 8
                and all(isinstance(o, (str, int, float)) for o in opts)):
            errors.append(f"{where}: needs 2-8 options")
            return None
        opts = [str(o) for o in opts]
        ans = it.get("answer")
        if t == "choice":
            if isinstance(ans, list) and len(ans) == 1:
                ans = ans[0]
            if not (isinstance(ans, int) and not isinstance(ans, bool)
                    and 0 <= ans < len(opts)):
                errors.append(f"{where}: answer must be an option index")
                return None
        else:
            if isinstance(ans, int) and not isinstance(ans, bool):
                ans = [ans]
            if not (isinstance(ans, list) and ans and all(
                    isinstance(a, int) and 0 <= a < len(opts) for a in ans)):
                errors.append(f"{where}: answer must be a list of indexes")
                return None
            ans = sorted(set(ans))
        out.update(options=opts, answer=ans)
    elif t == "tf":
        ans = it.get("answer")
        if isinstance(ans, str) and ans.strip().lower() in ("true", "false"):
            ans = ans.strip().lower() == "true"
        if not isinstance(ans, bool):
            errors.append(f"{where}: answer must be true or false")
            return None
        out["answer"] = ans
    elif t == "order":
        ans = _words(it.get("answer"))
        if len(ans) < 2:
            errors.append(f"{where}: an order item needs an answer of at least 2 words")
            return None
        extra = _words(it.get("extra") if it.get("extra") is not None else it.get("distractors"))
        alts = []
        for a in (it.get("alts") or []) if isinstance(it.get("alts"), list) else []:
            w = _words(a)
            if len(w) >= 2 and w != ans:
                alts.append(w)
        out.update(answer=ans, extra=extra, alts=alts)
    elif t == "match":
        pairs = _pairs(it.get("pairs") if it.get("pairs") is not None else it.get("answer"))
        if not (2 <= len(pairs) <= 8):
            errors.append(f"{where}: a match item needs 2-8 pairs [left, right]")
            return None
        lefts = [_norm_text(a) for a, _b in pairs]
        rights = [_norm_text(b) for _a, b in pairs]
        if len(set(lefts)) != len(lefts) or len(set(rights)) != len(rights):
            errors.append(f"{where}: every left and every right in a match item must differ")
            return None
        out["pairs"] = pairs
    else:  # type
        ans = it.get("answer")
        if isinstance(ans, (str, int, float)) and not isinstance(ans, bool):
            ans = [ans]
        if not (isinstance(ans, list) and ans):
            errors.append(f"{where}: answer must be a text or list of texts")
            return None
        out["answer"] = [str(a) for a in ans if str(a).strip()]
        if not out["answer"]:
            errors.append(f"{where}: answer is empty")
            return None
    return out


def parse_plan(text, known=()):
    """Return (plan, warnings). Raises ValueError with a readable message.
    `known`: lesson titles outside this text that "requires" may point to."""
    data = _extract_json(text)
    if not isinstance(data, dict):
        raise ValueError("The top level must be an object { ... }.")
    units_in = data.get("units")
    if not isinstance(units_in, list) or not units_in:
        raise ValueError('Missing "units" (a list of units with lessons).')
    warnings = []
    units = []
    for ui, u in enumerate(units_in, 1):
        if not isinstance(u, dict):
            warnings.append(f"unit {ui}: not an object, skipped")
            continue
        lessons = []
        for li, l in enumerate(u.get("lessons") or [], 1):
            where = f"unit {ui} lesson {li}"
            if not isinstance(l, dict):
                warnings.append(f"{where}: not an object, skipped")
                continue
            items = []
            for ii, it in enumerate(l.get("items") or [], 1):
                n = _norm_item(it, f"{where} item {ii}", warnings)
                if n:
                    items.append(n)
            if not any(i["type"] != "info" for i in items):
                warnings.append(f"{where}: no usable questions, skipped")
                continue
            lesson = {"title": _s(l.get("title")) or f"Lesson {li}",
                      "intro": _s(l.get("intro")), "items": items}
            needs = l.get("requires")
            needs = [needs] if isinstance(needs, str) else needs
            if isinstance(needs, list) and needs:
                lesson["requires"] = [_s(t) for t in needs if _s(t)]
            lessons.append(lesson)
        if lessons:
            units.append({"title": _s(u.get("title")) or f"Unit {ui}",
                          "lessons": lessons})
        else:
            warnings.append(f"unit {ui}: no usable lessons, skipped")
    if not units:
        raise ValueError("No usable lessons found." + (
            "\n" + "\n".join(warnings[:6]) if warnings else ""))
    plan = {"title": _s(data.get("title")) or "Untitled course",
            "topic": _s(data.get("topic")), "level": _s(data.get("level")),
            "description": _s(data.get("description")), "units": units}
    linked = _link_lessons(units, known, warnings)
    mode = _s(data.get("mode")).lower()
    if linked:
        mode = "map"
    if mode not in MODES:
        mode = "lesson" if sum(len(u["lessons"]) for u in units) == 1 else "course"
    plan["mode"] = mode
    plan["id"] = plan_id(plan)
    return plan, warnings


def _title_key(title):
    """The same lesson, however the AI punctuated it the second time."""
    words = re.sub(r"[^\w]+", " ", str(title).lower().replace("&", " and ")).split()
    return " ".join(words) or " ".join(str(title).lower().split())


def _link_lessons(units, known, warnings):
    """Turn each "requires" into real lesson titles; drop unknown ones and any
    that would make a circle (those lessons could never be unlocked)."""
    lessons = [l for u in units for l in u["lessons"]]
    titles = {_title_key(t): t for t in known}
    mine = {}
    for l in lessons:
        mine.setdefault(_title_key(l["title"]), l)
    titles.update({k: l["title"] for k, l in mine.items()})
    state = {}                          # key -> 1 being walked, 2 finished

    def walk(key):
        state[key] = 1
        lesson = mine[key]
        keep = []
        for name in lesson.get("requires", []):
            need = _title_key(name)
            if need not in titles:
                warnings.append(f"{lesson['title']}: no lesson called '{name}'")
            elif state.get(need) == 1:
                warnings.append(f"{lesson['title']}: '{name}' would make a circle, ignored")
            else:
                if need in mine and need not in state:
                    walk(need)
                if titles[need] not in keep:
                    keep.append(titles[need])
        if keep:
            lesson["requires"] = keep
        else:
            lesson.pop("requires", None)
        state[key] = 2

    for key in mine:
        if key not in state:
            walk(key)
    return any("requires" in l for l in lessons)


def plan_id(plan):
    body = json.dumps(plan.get("units"), sort_keys=True, ensure_ascii=False)
    h = hashlib.sha1((plan.get("title", "") + body).encode("utf-8"))
    return "p_" + h.hexdigest()[:10]


# ---- answers --------------------------------------------------------------
def _norm_text(s):
    s = re.sub(r"\s+", " ", str(s).strip().lower())
    return s.strip(" .!;")


def check_answer(item, given):
    """given: int (choice) / list of int (multi) / bool (tf) / str (type)."""
    t = item["type"]
    if t == "choice":
        return given == item["answer"]
    if t == "multi":
        return sorted(set(given or [])) == item["answer"]
    if t == "tf":
        return given is item["answer"]
    if t == "order":
        g = [_norm_text(w) for w in (given or [])]
        if not g:
            return False
        return any(g == [_norm_text(w) for w in ans] for ans in [item["answer"]] + list(item.get("alts") or []))
    if t == "type":
        g = _norm_text(given or "")
        return bool(g) and any(g == _norm_text(a) for a in item["answer"])
    if t == "match":
        g = list(given or [])
        want = [b for _a, b in item["pairs"]]
        return len(g) == len(want) and all(
            x is not None and _norm_text(x) == _norm_text(w) for x, w in zip(g, want))
    return True


_ARTICLES = re.compile(r"^(a|an|the) ")


def _plain(text):
    """Without accents, punctuation and a leading article."""
    text = unicodedata.normalize("NFKD", _norm_text(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"[^\w\s]", " ", text)
    return _ARTICLES.sub("", " ".join(text.split()))


def _slips(a, b):
    """Typing slips between two strings: a wrong, missing, extra or swapped
    letter counts one."""
    before, row = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            best = min(row[j] + 1, new[j - 1] + 1, row[j - 1] + (x != y))
            if before and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, before[j - 2] + 1)
            new.append(best)
        before, row = row, new
    return row[-1]


def close_hint(item, given):
    """For a typed answer that is wrong only in spelling: what to look at.
    "" when it is simply right or wrong. Numbers have to be exact."""
    if item.get("type") != "type" or check_answer(item, given):
        return ""
    mine = _plain(given or "")
    if not mine:
        return ""
    for answer in item["answer"]:
        want = _plain(answer)
        if re.findall(r"\d+", want) != re.findall(r"\d+", mine) or not re.search(r"[^\d\s]", want):
            continue
        if mine == want:
            return "Check the accents, punctuation or the little words."
        allowed = 0 if len(want) < 4 else 1 if len(want) < 8 else 2
        if _slips(mine, want) <= allowed:
            if len(mine) < len(want):
                return "A letter is missing."
            if len(mine) > len(want):
                return "There is a letter too many."
            if sorted(mine) == sorted(want):
                return "Two letters are the wrong way round."
            return "A letter is wrong."
    return ""


def answer_text(item):
    t = item["type"]
    if t == "choice":
        return item["options"][item["answer"]]
    if t == "multi":
        return ", ".join(item["options"][i] for i in item["answer"])
    if t == "tf":
        return "True" if item["answer"] else "False"
    if t == "type":
        return " / ".join(item["answer"])
    if t == "order":
        return " ".join(item["answer"])
    if t == "match":
        return "; ".join(f"{a} = {b}" for a, b in item["pairs"])
    return ""


def how_to_answer(item):
    """One line telling the learner HOW to answer this kind of question."""
    return {"choice": "Tap the one option you think is right, then press Check.",
            "multi": "More than one option can be right - tap every one that applies.",
            "tf": "Decide if the statement is true or false.",
            "type": "Type the answer in the box (capitals and spaces do not matter).",
            "order": "Tap the words below in the right order to build the answer.",
            "match": "Tap one on the left, then its partner on the right. Tap a pair to undo it."
            }.get(item.get("type"), "")


def hint_text(item, level=1):
    """A hint that never gives the answer away outright. The item's own 'hint' wins."""
    if item.get("hint"):
        return str(item["hint"])
    t = item.get("type")
    if t == "type":
        a = (item.get("answer") or [""])[0]
        words = a.split()
        if level <= 1:
            return f"The answer has {len(words)} word(s) and starts with \"{a[:1]}\"."
        return f"It starts with \"{a[:max(2, len(a) // 3)]}...\" ({len(a)} letters)."
    if t == "order":
        return f"The first word is \"{item['answer'][0]}\"."
    if t == "match":
        a, b = item["pairs"][min(max(level, 1), len(item["pairs"])) - 1]
        return f"\"{a}\" goes with \"{b}\"."
    if t == "multi":
        return f"{len(item['answer'])} of the options are right."
    if t == "tf":
        return "Think about whether any word makes it only sometimes true."
    if t == "choice":
        return "Cross out the options that are clearly wrong first."
    return ""


def wrong_option(item, skip=()):
    """Index of one wrong option to cross out (choice / multi), or None."""
    ans = item.get("answer")
    right = set(ans) if isinstance(ans, list) else {ans}
    for i in range(len(item.get("options") or [])):
        if i not in right and i not in skip:
            return i
    return None


# ---- storage --------------------------------------------------------------
def _dir():
    return app_data.subdir(LEARN_DIR)


def _plans_dir():
    p = os.path.join(_dir(), "plans")
    os.makedirs(p, exist_ok=True)
    return p


def _atomic_write_json(path, data):
    write_json_atomic(path, data, ensure_ascii=False, indent=1)


def save_plan(plan):
    _atomic_write_json(os.path.join(_plans_dir(), plan["id"] + ".json"), plan)
    return plan["id"]


def load_plan(pid):
    return read_json(os.path.join(_plans_dir(), pid + ".json"), None)


def list_plans():
    out = []
    for fn in sorted(os.listdir(_plans_dir())):
        if fn.endswith(".json"):
            p = load_plan(fn[:-5])
            if p:
                out.append(p)
    return out


def ordered_plans(st, plans):
    """The courses in the order of the path: the chosen order, newer ones at the end."""
    place = {pid: i for i, pid in enumerate(st.get("course_order") or [])}
    return sorted(plans, key=lambda p: place.get(p["id"], len(place)))


def move_course_up(st, plans, pid):
    """Swap a course with the one before it on the path."""
    ids = [p["id"] for p in ordered_plans(st, plans)]
    i = ids.index(pid)
    if i:
        ids[i - 1], ids[i] = ids[i], ids[i - 1]
    st["course_order"] = ids


def delete_plan(pid):
    try:
        os.remove(os.path.join(_plans_dir(), pid + ".json"))
    except OSError:
        pass
    st = load_progress()
    st["plans"].pop(pid, None)
    save_progress(st)


def load_progress():
    st = read_json(os.path.join(_dir(), PROGRESS_FILE), {})
    if not isinstance(st, dict):
        st = {}
    st.setdefault("xp", 0)
    st.setdefault("streak", 0)
    st.setdefault("last_day", "")
    if not isinstance(st.get("plans"), dict):
        st["plans"] = {}
    return st


def save_progress(st):
    _atomic_write_json(os.path.join(_dir(), PROGRESS_FILE), st)


# ---- resume: pick a lesson up where you left it --------------------------------
def save_resume(st, pid, run):
    """Remember an unfinished lesson or practice round (one slot per course).
    `run` is the runner state: kind, ui, li, title, steps, pos, correct, total, records."""
    keep = ("kind", "ui", "li", "title", "steps", "pos", "correct", "total", "records")
    state = {k: run[k] for k in keep if k in run}
    state["ts"] = time.time()
    st["plans"].setdefault(pid, {})["resume"] = state


def get_resume(st, pid):
    """The saved run for a course, or None when missing or unusable."""
    r = st["plans"].get(pid, {}).get("resume")
    if not isinstance(r, dict) or not isinstance(r.get("steps"), list):
        return None
    pos = r.get("pos")
    if not isinstance(pos, int) or not (0 <= pos < len(r["steps"])):
        return None
    if not all(isinstance(s, dict) and s.get("type") for s in r["steps"]):
        return None
    return r


def clear_resume(st, pid):
    st["plans"].get(pid, {}).pop("resume", None)


def latest_resume(st, plans):
    """(plan, run) of the most recently saved unfinished run across `plans`, or None."""
    best = None
    for p in plans:
        r = get_resume(st, p["id"])
        if r and (best is None or r.get("ts", 0) > best[1].get("ts", 0)):
            best = (p, r)
    return best


def resume_label(run):
    n = len(run["steps"])
    return f"{run.get('title') or 'Lesson'}  (step {run['pos'] + 1}/{n})"


def lesson_key(ui, li):
    return f"{ui}.{li}"


def lesson_done(st, pid, ui, li):
    return lesson_key(ui, li) in st["plans"].get(pid, {}).get("done", {})


def best_score(st, pid, ui, li):
    return st["plans"].get(pid, {}).get("done", {}).get(lesson_key(ui, li))


def _touch_day(st, today):
    last = st.get("last_day", "")
    if last != today:
        try:
            gap = (datetime.date.fromisoformat(today)
                   - datetime.date.fromisoformat(last)).days if last else None
        except ValueError:
            gap = None
        st["streak"] = st["streak"] + 1 if gap == 1 else 1
        st["last_day"] = today


def is_graded(st, pid):
    """Points and scores are optional per course (default on)."""
    return st["plans"].get(pid, {}).get("graded", True)


def set_graded(st, pid, on):
    st["plans"].setdefault(pid, {})["graded"] = bool(on)


def record_lesson(st, pid, ui, li, correct, total, today=None, graded=None):
    """Update xp / streak / best score in `st`. Returns the xp gained (0 when the
    course is not graded: the lesson still counts as done)."""
    today = today or datetime.date.today().isoformat()
    graded = is_graded(st, pid) if graded is None else graded
    pct = int(round(100 * correct / total)) if total else 100
    done = st["plans"].setdefault(pid, {}).setdefault("done", {})
    k = lesson_key(ui, li)
    first = k not in done
    done[k] = max(pct, done.get(k, 0))
    gained = (correct * XP_PER_CORRECT + (XP_LESSON_BONUS if first else 0)) if graded else 0
    st["xp"] += gained
    _touch_day(st, today)
    return gained


XP_PER_PRACTICE = 5


def record_practice(st, pid, correct, today=None, graded=None):
    """A practice round (mixed, retry, AI follow-up): half XP per right answer, no bonus."""
    today = today or datetime.date.today().isoformat()
    graded = is_graded(st, pid) if graded is None else graded
    gained = correct * XP_PER_PRACTICE if graded else 0
    st["xp"] += gained
    _touch_day(st, today)
    return gained


def current_streak(st, today=None):
    """Streak as displayed: 0 if the last study day is older than yesterday."""
    today = datetime.date.fromisoformat(today) if today \
        else datetime.date.today()
    try:
        last = datetime.date.fromisoformat(st.get("last_day", ""))
    except ValueError:
        return 0
    return st["streak"] if (today - last).days <= 1 else 0


def next_lesson(st, plan):
    """(unit_index, lesson_index) of the first unfinished lesson, or None."""
    for ui, u in enumerate(plan["units"]):
        for li, les in enumerate(u["lessons"]):
            if (not lesson_done(st, plan["id"], ui, li)
                    and (plan.get("mode") != "map" or not missing_for(st, plan, les))):
                return ui, li
    return None


def _positions(plan):
    """lesson title key -> (unit index, lesson index)."""
    out = {}
    for ui, u in enumerate(plan["units"]):
        for li, les in enumerate(u["lessons"]):
            out.setdefault(_title_key(les["title"]), (ui, li))
    return out


def missing_for(st, plan, lesson):
    """Titles this lesson requires that are not finished yet."""
    where = _positions(plan)
    return [t for t in lesson.get("requires", [])
            if _title_key(t) in where
            and not lesson_done(st, plan["id"], *where[_title_key(t)])]


def unlocked_by(st, plan, ui, li):
    """Titles that are open now because lesson (ui, li) is finished."""
    done = _title_key(plan["units"][ui]["lessons"][li]["title"])
    return [les["title"]
            for u_i, u in enumerate(plan["units"])
            for l_i, les in enumerate(u["lessons"])
            if done in map(_title_key, les.get("requires", []))
            and not lesson_done(st, plan["id"], u_i, l_i)
            and not missing_for(st, plan, les)]


def map_layout(plan):
    """Where the knowledge map draws each lesson. Rows go from the starting
    lessons downwards; "x" and "columns" are in node widths.
    Returns {"nodes": [{"ui", "li", "title", "x", "row"}], "edges": [(from, to)],
    "columns", "rows"}; edges are pairs of node indexes."""
    where = _positions(plan)
    index, nodes, needs = {}, [], []
    for ui, u in enumerate(plan["units"]):
        for li, les in enumerate(u["lessons"]):
            index[ui, li] = len(nodes)
            nodes.append({"ui": ui, "li": li, "title": les["title"]})
    for u in plan["units"]:
        for les in u["lessons"]:
            needs.append([index[where[_title_key(t)]] for t in les.get("requires", [])
                          if _title_key(t) in where])
    depth = {}

    def row(i, seen=()):
        if i not in depth:
            depth[i] = 1 + max((row(n, seen + (i,)) for n in needs[i] if n not in seen),
                               default=-1)
        return depth[i]

    rows = {}
    for i in range(len(nodes)):
        rows.setdefault(row(i), []).append(i)
    columns = max((len(r) for r in rows.values()), default=1)
    for r in sorted(rows):
        # below its parents where possible: fewer lines cross
        rows[r].sort(key=lambda i: (sum(nodes[n]["x"] for n in needs[i] if "x" in nodes[n])
                                    / len(needs[i])) if needs[i] else (columns - 1) / 2)
        for k, i in enumerate(rows[r]):
            nodes[i].update(x=(columns - len(rows[r])) / 2 + k, row=r)
    return {"nodes": nodes, "edges": [(n, i) for i in range(len(nodes)) for n in needs[i]],
            "columns": columns, "rows": len(rows)}


def plan_counts(st, plan):
    total = sum(len(u["lessons"]) for u in plan["units"])
    done = sum(1 for ui, u in enumerate(plan["units"])
               for li, _ in enumerate(u["lessons"])
               if lesson_done(st, plan["id"], ui, li))
    return done, total


# ---- course path (the milestone view) ---------------------------------------
XP_UNIT_BONUS = 50
XP_COURSE_BONUS = 100
ZIGZAG = (0, 1, 2, 1, 0, -1, -2, -1)        # sideways step of each node on the path


def stars(score):
    """0 = not done, 1-3 by best score: under 60% = 1, 60-89% = 2, 90%+ = 3."""
    if score is None:
        return 0
    return 3 if score >= 90 else 2 if score >= 60 else 1


def lesson_state(st, plan, ui, li):
    """'done', 'current' (the next one to do), 'open' (free to try) or 'locked'.
    Lessons are done in order unless the learner turned on "open all lessons"."""
    pid = plan["id"]
    if lesson_done(st, pid, ui, li):
        return "done"
    if plan.get("mode") == "map":       # everything unlocked can be started
        if not missing_for(st, plan, plan["units"][ui]["lessons"][li]):
            return "current"
        return "open" if st.get("free_roam") else "locked"
    nxt = next_lesson(st, plan)
    if nxt == (ui, li):
        return "current"
    return "open" if (st.get("free_roam") or plan.get("mode") == "general") else "locked"


def unit_progress(st, plan, ui):
    """(lessons done, lessons in the unit)."""
    n = len(plan["units"][ui]["lessons"])
    return sum(1 for li in range(n) if lesson_done(st, plan["id"], ui, li)), n


def unit_complete(st, plan, ui):
    done, n = unit_progress(st, plan, ui)
    return n > 0 and done == n


def path_nodes(st, plan):
    """The course as a list of nodes for the path screen, in order:
    {"kind": "unit", "ui", "title", "done", "total"}            a unit banner
    {"kind": "lesson", "ui", "li", "title", "state", "stars", "col"}
    {"kind": "milestone", "ui", "state": "done"|"locked", "col"}  end-of-unit trophy
    `col` is the sideways step (-2..2) that makes the path wind."""
    nodes, k = [], 0
    for ui, u in enumerate(plan["units"]):
        done, total = unit_progress(st, plan, ui)
        nodes.append({"kind": "unit", "ui": ui, "title": u["title"], "done": done, "total": total})
        for li, les in enumerate(u["lessons"]):
            nodes.append({"kind": "lesson", "ui": ui, "li": li, "title": les["title"],
                          "state": lesson_state(st, plan, ui, li),
                          "stars": stars(best_score(st, plan["id"], ui, li)),
                          "col": ZIGZAG[k % len(ZIGZAG)]})
            k += 1
        nodes.append({"kind": "milestone", "ui": ui,
                      "state": "done" if done == total and total else "locked",
                      "col": ZIGZAG[k % len(ZIGZAG)]})
        k += 1
    return nodes


def award_milestones(st, plan, ui, graded=None):
    """After a lesson: bonus XP the first time unit `ui` (and then the whole course) is
    complete. Returns (xp_gained, ["Unit complete!", ...]). Safe to call repeatedly."""
    pid = plan["id"]
    graded = is_graded(st, pid) if graded is None else graded
    prog = st["plans"].setdefault(pid, {})
    given = prog.setdefault("milestones", [])
    gained, notes = 0, []
    if unit_complete(st, plan, ui) and f"u{ui}" not in given:
        given.append(f"u{ui}")
        gained += XP_UNIT_BONUS
        notes.append(f"Unit complete: {plan['units'][ui]['title']}")
    if next_lesson(st, plan) is None and "course" not in given:
        given.append("course")
        gained += XP_COURSE_BONUS
        notes.append("Course complete!")
    if not graded:
        gained = 0
    st["xp"] += gained
    return gained, notes


# ---- review, mistakes, practice, AI follow-ups ------------------------------
MAX_MISSED = 40


def given_text(item, given):
    """What the learner answered, as readable text."""
    t = item["type"]
    try:
        if t == "choice":
            return item["options"][given]
        if t == "multi":
            return ", ".join(item["options"][i] for i in sorted(given or [])) or "(nothing)"
        if t == "tf":
            return "True" if given else "False"
        if t == "order":
            return " ".join(given or []) or "(nothing)"
        if t == "match":
            return "; ".join(f"{a} = {g if g is not None else '?'}"
                             for (a, _b), g in zip(item["pairs"], given or [])) or "(nothing)"
    except (IndexError, TypeError):
        return "(nothing)"
    return str(given or "").strip() or "(nothing)"


def make_record(item, given, ok, first=True):
    """One answered question, for the review."""
    return {"q": item["q"], "type": item["type"], "given": given_text(item, given),
            "answer": answer_text(item), "explain": item.get("explain", ""),
            "ok": bool(ok), "first": bool(first), "item": clean_item(item)}


def clean_item(item):
    return {k: v for k, v in item.items() if not k.startswith("_")}


def review_summary(records):
    """First attempts only: {"right": [...], "wrong": [...], "total", "pct"}."""
    firsts = [r for r in records if r.get("first")]
    right = [r for r in firsts if r["ok"]]
    wrong = [r for r in firsts if not r["ok"]]
    total = len(firsts)
    return {"right": right, "wrong": wrong, "total": total,
            "pct": int(round(100 * len(right) / total)) if total else 100}


def note_results(st, pid, records):
    """Remember questions answered wrong (for 'practice what I missed') and forget the
    ones answered right now. Only first attempts count."""
    prog = st["plans"].setdefault(pid, {})
    missed = [m for m in prog.get("missed", []) if isinstance(m, dict) and m.get("q")]
    for r in records:
        if not r.get("first") or not isinstance(r.get("item"), dict):
            continue
        missed = [m for m in missed if m["q"] != r["q"]]
        if not r["ok"]:
            missed.append(r["item"])
    prog["missed"] = missed[-MAX_MISSED:]


def missed_items(st, plan):
    """Questions still to be got right, as normalized items."""
    return [dict(m) for m in st["plans"].get(plan["id"], {}).get("missed", [])
            if isinstance(m, dict) and m.get("q")]


def all_questions(plan):
    return [i for u in plan["units"] for l in u["lessons"] for i in l["items"]
            if i["type"] != "info"]


def mixed_items(plan, n=10, rng=None):
    """A random practice round over the whole course."""
    import random
    qs = all_questions(plan)
    (rng or random).shuffle(qs)
    return qs[:n]


FOLLOWUP_PROMPT = """\
A learner is studying: {topic} (level: {level}).
They got these questions wrong:

{wrong}

Write {n} NEW questions, different from those, that test the same ideas in a fresh way so
they can practise their weak spots. Reply with ONLY one JSON object (no fences, no
commentary):
{{"items": [
  {{"type": "choice", "q": "...", "options": ["A", "B", "C"], "answer": 1, "explain": "..."}},
  {{"type": "tf", "q": "...", "answer": true, "explain": "..."}},
  {{"type": "type", "q": "...", "answer": ["accepted answer"], "explain": "..."}},
  {{"type": "order", "q": "Put in order: ...", "answer": ["w1", "w2", "w3"], "extra": ["wrong"], "explain": "..."}},
  {{"type": "multi", "q": "...", "options": ["A", "B", "C"], "answer": [0, 2], "explain": "..."}},
  {{"type": "match", "q": "Match ...", "pairs": [["a", "1"], ["b", "2"]], "explain": "..."}}
]}}
"answer" for choice is the 0-based option index; for multi a list of indexes; for tf
true/false; for type a list of short accepted answers. Every "explain" says why the
right answer is right and why the tempting wrong answer is wrong.
"""


def build_followup_prompt(plan, wrong, n=4):
    lines = []
    for i, r in enumerate(wrong[:8], 1):
        lines.append(f"{i}. {r['q']}\n   They answered: {r['given']}\n   Correct: {r['answer']}")
    return FOLLOWUP_PROMPT.format(topic=plan.get("topic") or plan.get("title", ""),
                                  level=plan.get("level") or "beginner",
                                  wrong="\n".join(lines), n=max(1, min(int(n), 8)))


def parse_items(text):
    """(items, warnings) from an AI reply holding {"items": [...]} or a bare list."""
    data = _extract_json_any(text)
    raw = data.get("items") if isinstance(data, dict) else data
    if not isinstance(raw, list):
        raise ValueError('No "items" list found.')
    warns, items = [], []
    for i, it in enumerate(raw, 1):
        n = _norm_item(it, f"item {i}", warns)
        if n and n["type"] != "info":
            items.append(n)
    if not items:
        raise ValueError("No usable questions came back.")
    return items, warns


def _extract_json_any(text):
    return loads_tolerant(text)[0]


GRADE_SYSTEM = ("You grade one answer from a learner. Be fair: accept a different wording, "
                "a synonym, a small typo, or another correct way of writing the same thing "
                "(for example 0.5 and 1/2). Reject an answer that is really different or "
                "missing a key part. Reply with ONLY this JSON object: "
                '{"correct": true or false, "feedback": "one short sentence for the learner"}')


def ai_grade(item, given, cfg=None):
    """Ask the AI whether a typed answer is acceptable although it did not match.
    Returns (correct, feedback). Raises core.ai_core.AIError."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    text = (f"Question: {item['q']}\nExpected answer: {answer_text(item)}\n"
            + (f"Explanation: {item['explain']}\n" if item.get("explain") else "")
            + f"Learner's answer: {given_text(item, given)}")
    out = ai_core.chat(GRADE_SYSTEM, text, cfg, max_tokens=300, tool="learn")
    obj = ai_core.extract_json(out)
    if not obj or "correct" not in obj:
        raise ai_core.AIError("The AI's grading wasn't usable. Try again.")
    ok = obj["correct"]
    if isinstance(ok, str):
        ok = ok.strip().lower() in ("true", "yes")
    return bool(ok), str(obj.get("feedback") or "").strip()[:300]


WHY_SYSTEM = ("You are a patient tutor. A learner got a question wrong. In at most 4 short "
              "bullet lines (each starting with '- '): say what their answer shows they may have "
              "misunderstood, why the correct answer is right, and one tip to remember it. "
              "Plain words, no long paragraphs, no greeting.")


def ai_why(item, given, cfg=None):
    """Ask the AI why the learner's answer is wrong. Returns short text.
    Raises core.ai_core.AIError."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    text = (f"Question: {item['q']}\n"
            + (("Options: " + "; ".join(item["options"]) + "\n") if item.get("options") else "")
            + f"Correct answer: {answer_text(item)}\n"
            + f"Learner's answer: {given_text(item, given) or '(they did not know)'}\n"
            + (f"Existing explanation: {item['explain']}" if item.get("explain") else ""))
    return ai_core.chat(WHY_SYSTEM, text, cfg, max_tokens=400, tool="learn")


def ai_followups(plan, wrong, n=4, cfg=None):
    """Ask the configured AI for fresh questions on what the learner got wrong.
    Returns a list of items. Raises core.ai_core.AIError."""
    from core import ai_core
    cfg = cfg or ai_core.load()
    if not wrong:
        raise ai_core.AIError("There is nothing wrong to practise.")
    text = ai_core.chat("You write practice questions. Reply with ONLY the JSON object asked for.",
                        build_followup_prompt(plan, wrong, n), cfg,
                        timeout=max(cfg["timeout"], 200), max_tokens=3000,
                        tool="learn")
    try:
        return parse_items(text)[0]
    except ValueError as e:
        raise ai_core.AIError(f"The model's questions weren't usable ({e}). Try again, or use a bigger model.")
