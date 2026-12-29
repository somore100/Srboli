# A course written lesson by lesson. run: python3 tests/test_course_staged.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json, os, sys, tempfile
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from core import learn_core as L

PLAN = {"title": "AI", "units": [{"title": "Basics", "lessons": [{"title": "One"}, {"title": "Two"}]},
                                 {"title": "Vision", "lessons": [{"title": "Three", "covers": "images"}]}]}


def chat(system, user, cfg, **kw):
    asked.append(user)
    if "only the plan" in user:
        return json.dumps(PLAN)
    if "the lesson: Two" in user:
        return "not json"
    reply = {"title": "x", "units": [{"title": "u", "lessons": [{"title": "other", "intro": "- a",
             "items": [{"type": "tf", "q": "Sure?", "answer": True}]}]}]}
    return "```json\n" + json.dumps(reply) + "\n```"


def titles(plan):
    return [l["title"] for u in plan["units"] for l in u["lessons"]]


asked, seen = [], []
plan, warns = L.ai_course_staged("AI", chat=chat, progress=lambda *a: seen.append(a))
assert titles(plan) == ["One", "Three"], plan
assert "2 of 3" in warns[0] and seen[-1] == (3, 3, "Three") and len(asked) == 5      # Two twice

# stopping keeps what is written
stop = []
plan, warns = L.ai_course_staged("AI", chat=chat, cancelled=lambda: bool(stop),
                                 progress=lambda i, total, t: i == 1 and stop.append(1) if total else None)
assert titles(plan) == ["One"] and "Stopped early" in warns[0], (plan, warns)
print("staged course OK")
