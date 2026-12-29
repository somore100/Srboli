# tests/test_learn_grade.py - AI grading of a typed answer (core only, no network)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import ai_core, learn_core as L

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

seen = []
reply = {"t": '```json\n{"correct": true, "feedback": "Same thing, said differently."}\n```'}
def fake_chat(system, user, cfg=None, timeout=None, max_tokens=2048, tool=None, profile=None):
    seen.append((system, user, tool))
    return reply["t"]
ai_core.chat = fake_chat
item = {"type": "type", "q": "What is 1/2 as a decimal?", "answer": ["0.5"]}
ok, why = L.ai_grade(item, "point five", cfg={"timeout": 60})
check("accepts", ok is True and "differently" in why, (ok, why))
check("sends question, expected and given, for the learn tool",
      "1/2" in seen[-1][1] and "0.5" in seen[-1][1] and "point five" in seen[-1][1] and seen[-1][2] == "learn")
reply["t"] = '{"correct": "no", "feedback": "Different number."}'
check("rejects", L.ai_grade(item, "0.25", cfg={"timeout": 60})[0] is False)
reply["t"] = "I think it is fine."
try:
    L.ai_grade(item, "x", cfg={"timeout": 60}); check("unusable answer raises", False)
except ai_core.AIError:
    check("unusable answer raises", True)
reply["t"] = "- You may have mixed up halves and quarters.\n- 1/2 is 0.5."
why = L.ai_why(item, "0.25", cfg={"timeout": 60})
check("why returns the tutor text, with question, correct and given answer sent",
      "mixed up" in why and "0.25" in seen[-1][1] and "0.5" in seen[-1][1] and seen[-1][2] == "learn")
check("a skipped question says so", (L.ai_why(item, "", cfg={"timeout": 60}), "(nothing)" in seen[-1][1])[1])
check("prompts ask why the wrong answer is wrong", "tempting wrong answer" in L.build_prompt("x", "beginner", "lesson"))
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
