# tests/test_json_repair.py - tolerant JSON reading for AI-written courses
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.json_repair import loads_tolerant
from core import learn_core as L

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

d, n = loads_tolerant('{"a": 1}')
check("plain json untouched", d == {"a": 1} and n == [])
d, n = loads_tolerant('Here you go:\n```json\n{"a": [1, 2,],}\n```\nEnjoy')
check("fence + trailing commas", d == {"a": [1, 2]}, n)
d, n = loads_tolerant('{“a”: 1}')
check("curly quotes", d == {"a": 1} and "replaced curly quotes" in n, n)
d, n = loads_tolerant('{"a": [1, 2,], "b": "“q”"}')
check("curly quotes inside a normal string stay text", d == {"a": [1, 2], "b": "“q”"}, d)
d, n = loads_tolerant('{“a”: “say "hi"”, "b": 2}')
check("curly-delimited string holding a straight quote", d == {"a": 'say "hi"', "b": 2}, d)
d, n = loads_tolerant('{"title": "T", "units": \\[ { "title": "U1", "lessons": \\[ \\] } \\]}')
check("escaped brackets from a chatbot", d == {"title": "T", "units": [{"title": "U1", "lessons": []}]}, d)
check("...and says so", any("Markdown backslashes" in x for x in n), n)
d, n = loads_tolerant('{"a": "snake\\_case and 2 \\* 3", "p": "C:\\Users\\Zed", "ok": "line\\nbreak \\"q\\" \\u00e9"}')
check("escapes inside strings", d == {"a": "snake_case and 2 * 3", "p": "C:\\Users\\Zed",
                                      "ok": "line\nbreak \"q\" \u00e9"}, d)
d, n = loads_tolerant('{"a": [1, 2,], "b": "x\\_y"}')
check("escapes plus trailing comma", d == {"a": [1, 2], "b": "x_y"}, d)
d, n = loads_tolerant('{"a": 1, // note\n "b": "x//y"}')
check("comments removed, strings kept", d == {"a": 1, "b": "x//y"}, d)
d, n = loads_tolerant('Sure! {"a": 1} hope it helps')
check("chatter around json", d == {"a": 1})
try:
    loads_tolerant('{\n "a": 1\n "b": 2\n}')
    check("broken json raises", False)
except ValueError as e:
    check("error names line and shows it", "Line 3" in str(e) and '"b": 2' in str(e), str(e))
for bad in ("", "no json here"):
    try:
        loads_tolerant(bad); check("raises for " + repr(bad), False)
    except ValueError:
        check("raises for " + repr(bad), True)
plan, w = L.parse_plan('```json\n{"title":"T","units":[{"title":"U","lessons":[{"title":"L","items":[{"type":"tf","q":"Q?","answer":true},],}],}],}\n```')
check("course with trailing commas imports", plan["title"] == "T", plan)

print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
