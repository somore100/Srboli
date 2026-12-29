# tests/test_search_phrases.py - the Dashboard search understands everyday phrases.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import dashboard_core as dash
from screens import registry as R

menu = [(r, R.LABELS[r]) for r, _m, _c in R.SCREENS if r in R.LABELS]
search = lambda q: [r for r, _l in dash.search(menu, q, R.ALIASES, R.INTENTS)]

CASES = {                                   # phrase -> a tool that must be among the first 3
    "sort files": "file_sorter",
    "I want to sort my files": "file_sorter",
    "organise files": "file_sorter",
    "free up space": "cleanup",
    "how do I free up disk space": "cleanup",
    "compress photos": "image_tools",
    "compres photos": "image_tools",        # a typo
    "split a big file": "volumes",
    "merge pdf": "converter",
    "download a video": "video_dl",
    "read text aloud": "speech",
    "back up my folder": "backup",
    "set a timer": "loading_timer",
    "write notes": "text_editor",
    "pick a colour": "color_picker",
}
for phrase, want in CASES.items():
    got = search(phrase)
    assert want in got[:3], (phrase, got[:5])
# the old behaviour stays: names, aliases, one letter = start of a word, nothing = nothing
assert search("calc")[0] == "basic_tools" or "basic_tools" in search("calc")[:2]
assert search("") == [] and search("zzzz qqqq") == []
assert all(r in {m[0] for m in menu} for r in search("a"))
print("search phrases: OK")
assert [dash.stem(w) for w in ("files", "photos", "processes", "colours", "sorting", "bus", "glass")] == \
    ["file", "photo", "process", "colour", "sort", "bus", "glass"]
assert search("sort files")[:3] == ["file_sorter", "gallery", "explorer"], search("sort files")
print("stems: OK")

# task words: what a person types when they know the job
for q, want in (("watch videos", "video"), ("play videos", "video"), ("turn off pc when done", "loading_timer"),
                ("compare text", "text_workbench"), ("what takes space", "disk_space"),
                ("remind me", "reminders"), ("make qr code", "qr")):
    assert want in search(q)[:3], (q, search(q)[:5])
print("task words OK")
