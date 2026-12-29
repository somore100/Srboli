# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
"""Tool search by sentence: the answer's shape is forced, and only real tools
come back. No network, no kivy."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import ai_core, ai_search

menu = [("music", "Music"), ("speech", "Speech"), ("reminders", "Reminders")]
seen = {}


def fake(system, user, cfg=None, max_tokens=0, tool=None, schema=None, **kw):
    seen["schema"], seen["system"] = schema, system
    return seen["reply"]


ai_core.chat = fake
seen["reply"] = '{"tools": ["speech", "speech", "made_up", "music"]}'
assert ai_search.ask("read this out", menu, {}) == [("speech", "Speech"), ("music", "Music")]
assert seen["schema"]["properties"]["tools"]["items"]["enum"] == ["music", "speech", "reminders"]
assert "speech: Speech" in seen["system"]
seen["reply"] = '{"tools": "music"}'          # what a small model sent without the shape
assert ai_search.ask("play songs", menu, {}) == [("music", "Music")]
seen["reply"] = "no idea"
try:
    ai_search.ask("zzz", menu, {})
    raise SystemExit("accepted nonsense")
except ai_core.AIError:
    pass
print("ai search OK")
