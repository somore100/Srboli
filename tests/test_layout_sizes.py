# needs kivy and a display (xvfb-run -a)
# tests/test_layout_sizes.py - every screen at phone, tablet and desktop window sizes.
#
# core/checks/layout.py lists what looks wrong (widgets off the window, text wider
# than its button, overlapping boxes, huge buttons). These are warnings for a person
# to read, so the test does not demand zero: it keeps tests/layout_baseline.json, the
# count of known findings per screen / size / kind, and FAILS ONLY WHEN A COUNT GOES
# UP (a new screen, or a change that squeezes one). When you fix something the count
# drops and the test says so; refresh the file with:
#     SRBOLI_LAYOUT_UPDATE=1 xvfb-run -a python3 tests/test_layout_sizes.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import sys
import tempfile

os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("layout sizes: skipped (needs a display)")
    sys.exit(0)

from core.checks import layout

BASELINE = os.path.join(ROOT, "tests", "layout_baseline.json")
results = layout.scan()
counts = {}
for (route, size), found in results.items():
    for kind, _what in found:
        key = f"{route}@{size[0]}x{size[1]}:{kind}"
        counts[key] = counts.get(key, 0) + 1

if os.environ.get("SRBOLI_LAYOUT_UPDATE"):
    with open(BASELINE, "w") as f:
        json.dump(counts, f, indent=1, sort_keys=True)
    print(f"layout sizes: baseline written ({len(counts)} known findings)")
    sys.exit(0)

known = json.load(open(BASELINE)) if os.path.exists(BASELINE) else {}
worse = {k: (known.get(k, 0), n) for k, n in counts.items() if n > known.get(k, 0)}
better = [k for k, n in known.items() if counts.get(k, 0) < n]
_kinds, lines = layout.summarize(results)
if worse:
    print("NEW layout problems (before -> now):")
    for key, (was, now) in sorted(worse.items()):
        print(f"  {key}: {was} -> {now}")
    print("\nAll findings:")
    print("\n".join("  " + l for l in lines))
    sys.exit(1)
if better:
    print(f"{len(better)} known finding(s) are gone - refresh the baseline "
          "(SRBOLI_LAYOUT_UPDATE=1) to keep it tight.")
print(f"layout sizes: OK ({sum(counts.values())} known warnings, none new)")
