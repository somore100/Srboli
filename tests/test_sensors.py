# tests/test_sensors.py - temperatures and fans from a pretend /sys, and the tab.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
os.environ.setdefault("KIVY_NO_ARGS", "1")

from core import sensors_core as core              # noqa: E402

root = tempfile.mkdtemp()


def chip(n, name, **files):
    d = os.path.join(root, f"hwmon{n}")
    os.makedirs(d)
    for key, value in dict(files, name=name).items():
        with open(os.path.join(d, key), "w") as f:
            f.write(f"{value}\n")


chip(0, "k10temp", temp1_input=61500, temp1_label="Tctl")
chip(1, "nvme", temp1_input=40000, temp1_crit=84850, temp2_input=-273000, temp3_input=39000,
     temp3_max=65261850)
chip(2, "thinkpad", fan1_input=2400, fan2_input="junk")
chip(3, "BAT1", in0_input=12000)

found = core.read(root, nvidia=False)
assert [s["part"] for s in found] == ["Processor", "Disk", "Disk", "Other"], found
assert core.hottest(found, "Processor") == 61.5 and found[0]["label"] == "Tctl"
assert found[1]["limit"] == 84.85 and found[2]["limit"] is None      # nonsense limit dropped
assert core.fastest_fan(found) == 2400 and core.hottest(found, "Graphics") is None
assert core.read(os.path.join(root, "nothing"), nvidia=False) == []
assert core.degrees(100, True) == "212 °F" and core.word(85) == "hot"

h = core.History(longest=100)
for t, v in ((0, 90), (50, 40), (101, 50), (102, 45)):
    h.add(t, {"a": v})
assert len(h.samples) == 3 and h.high["a"] == 90 and h.low["a"] == 40
assert [v for _, v in h.series("a", 100, points=1000)] == [40, 50, 45]
assert [v for _, v in h.series("a", 100)] == [40, 50]    # two in one slice: the higher stays
near = h.series("a", 1000)
assert near[-1][0] == 1.0 and near[0][0] > 0.9           # a little history sits at the right
assert [v for _, v in h.series("a", 10)] == [50, 45] and h.series("b", 10) == []

from screens.system_stats_screen import SystemStatsScreen     # noqa: E402

screen = SystemStatsScreen(name="system_stats")
view = screen.sensors_view
view.got(found, now=1.0)
view.got(found, now=3.0)
assert "62 °C" in view.summary.text and "2400 rpm" in view.summary.text, view.summary.text
assert view.graphs["Processor"].parent and not view.graphs["Graphics"].parent
assert not view.details.text and not view.options.parent
view.more.dispatch("on_release")
assert view.options.parent and "k10temp Tctl" in view.details.text
view.unit.text = "°F"
assert "143 °F" in view.summary.text
from screens.sensors_view import SensorsView          # noqa: E402
from screens.system_stats_screen import GraphWidget   # noqa: E402
again = SensorsView(GraphWidget)
assert again.settings["advanced"] and again.settings["fahrenheit"]   # remembered
view.got([], now=5.0)
assert "no temperatures" in view.summary.text and not view.graph_box.children
print("sensors OK")
