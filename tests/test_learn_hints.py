# tests/test_learn_hints.py - hints, "I don't know" and how-to text (core only)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import learn_core as L

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

typ = {"type": "type", "q": "Capital of France?", "answer": ["Paris"]}
check("type hint leaks only the start", "P" in L.hint_text(typ) and "Paris" not in L.hint_text(typ))
check("second type hint is longer", len(L.hint_text(typ, 2)) >= 10)
ch = {"type": "choice", "q": "q", "options": ["a", "b", "c"], "answer": 1}
w = L.wrong_option(ch)
check("wrong option is not the answer", w in (0, 2))
check("crossing out moves on", L.wrong_option(ch, {w}) not in (1, w, None))
check("own hint wins", L.hint_text(dict(ch, hint="think b")) == "think b")
for t in ("choice", "multi", "tf", "type", "order"):
    check("how-to for " + t, L.how_to_answer({"type": t}))
r = L.make_record(ch, "", False, True)
check("skipped question records as wrong", r["ok"] is False and r["answer"] == "b", r)
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
