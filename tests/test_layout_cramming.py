# needs kivy and a display (xvfb-run -a)
# Check that tool screens still fit on a compact 320x480 phone viewport.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
from collections import Counter

os.environ["KIVY_NO_ARGS"] = "1"
os.environ["KIVY_NO_FILELOG"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "config.json")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("layout cramming: skipped (needs a display)")
    sys.exit(0)

from core.checks import layout
from screens.registry import SCREENS

PHONE = (320, 480)
# Current findings at this deliberately small viewport. The assertions below
# fail if any screen gets worse or introduces another kind of overflow. Remove
# each entry when its UI is fixed; this is intentionally a small-device gate.
KNOWN_FINDINGS = {
    ("drawing", "tiny-text"): 1,
    ("gallery", "tiny-text"): 1,
    ("math_steps", "tiny-text"): 1,
    ("music", "tiny-text"): 3,
    ("drawing", "text-wider"): 2,
    ("music", "text-wider"): 1,
    ("precision_canvas", "off-window"): 1,
    ("script_mode", "text-wider"): 1,
    ("sync", "text-wider"): 1,
    ("text_workbench", "text-wider"): 1,
}

results = layout.scan(sizes=[PHONE])
expected_routes = {route for route, _module, _cls in SCREENS}
seen_routes = {route for route, size in results if size == PHONE}
assert seen_routes == expected_routes, (
    f"layout scan skipped screens: {sorted(expected_routes - seen_routes)}"
)

counts = Counter()
for (route, size), findings in results.items():
    if size != PHONE:
        continue
    for kind, _description in findings:
        counts[(route, kind)] += 1

worse = {
    key: (KNOWN_FINDINGS.get(key, 0), count)
    for key, count in counts.items()
    if count > KNOWN_FINDINGS.get(key, 0)
}
if worse:
    details = [
        f"{route} {kind}: {count} (known max {known})"
        for (route, kind), (known, count) in sorted(worse.items())
    ]
    raise AssertionError("new cramped-screen findings:\n  " + "\n  ".join(details))

known_now = sum(counts.values())
known_limit = sum(KNOWN_FINDINGS.values())
print(
    f"layout cramming: OK at {PHONE[0]}x{PHONE[1]} "
    f"({known_now} known findings, maximum {known_limit}, "
    f"{len(seen_routes)} screens checked)"
)
for (route, kind), count in sorted(counts.items()):
    if count:
        print(f"  known: {route} {kind} ({count})")
