# core/sensors_core.py - temperatures and fan speeds, read only. No Kivy.
# Linux says them in /sys/class/hwmon; NVIDIA cards through nvidia-smi.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import glob
import os
import subprocess
import sys
from collections import deque

HWMON = "/sys/class/hwmon"
PARTS = ("Processor", "Graphics", "Disk", "Wi-Fi", "Mainboard", "Other")
_CHIPS = (("coretemp", "Processor"), ("k10temp", "Processor"), ("zenpower", "Processor"),
          ("cpu", "Processor"), ("amdgpu", "Graphics"), ("radeon", "Graphics"),
          ("nouveau", "Graphics"), ("nvme", "Disk"), ("drivetemp", "Disk"),
          ("iwlwifi", "Wi-Fi"), ("mt7", "Wi-Fi"), ("ath", "Wi-Fi"), ("acpitz", "Mainboard"),
          ("nct", "Mainboard"), ("it8", "Mainboard"))
_NO_NVIDIA = False


def part_of(chip):
    chip = chip.lower()
    return next((part for start, part in _CHIPS if chip.startswith(start)), "Other")


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _number(path, scale=1.0):
    try:
        return int(_read(path)) / scale
    except ValueError:
        return None


def _hwmon(root):
    found = []
    for chip_dir in sorted(glob.glob(os.path.join(root, "hwmon*"))):
        chip = _read(os.path.join(chip_dir, "name")) or os.path.basename(chip_dir)
        for kind, scale in (("temp", 1000.0), ("fan", 1.0)):
            for path in sorted(glob.glob(os.path.join(chip_dir, kind + "*_input"))):
                base = path[:-len("_input")]
                value = _number(path, scale)
                if value is None or (kind == "temp" and not -40 < value < 150):
                    continue                    # some chips report nonsense for unused inputs
                limit = None
                if kind == "temp":
                    limit = _number(base + "_crit", scale) or _number(base + "_max", scale)
                    if limit is not None and not 30 <= limit <= 150:
                        limit = None
                label = _read(base + "_label") or os.path.basename(base)
                found.append({"id": f"{os.path.basename(chip_dir)}/{os.path.basename(base)}",
                              "kind": kind, "part": part_of(chip), "chip": chip,
                              "label": label, "value": value, "limit": limit})
    return found


def _nvidia():
    global _NO_NVIDIA
    if _NO_NVIDIA:
        return []
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu", "--format=csv,noheader,nounits"],
            timeout=3, stderr=subprocess.DEVNULL,
            creationflags=0x08000000 if sys.platform.startswith("win") else 0
        ).decode(errors="replace")
    except FileNotFoundError:
        _NO_NVIDIA = True                       # no such program: stop asking
        return []
    except Exception:
        return []
    found = []
    for i, row in enumerate(out.strip().splitlines()):
        name, _, temp = row.rpartition(",")
        try:
            found.append({"id": f"nvidia{i}", "kind": "temp", "part": "Graphics",
                          "chip": name.strip(), "label": "card", "value": float(temp),
                          "limit": None})
        except ValueError:
            pass
    return found


def read(root=HWMON, nvidia=True):
    return _hwmon(root) + (_nvidia() if nvidia else [])


def hottest(sensors, part):
    values = [s["value"] for s in sensors if s["kind"] == "temp" and s["part"] == part]
    return max(values) if values else None


def fastest_fan(sensors):
    values = [s["value"] for s in sensors if s["kind"] == "fan"]
    return max(values) if values else None


def word(celsius):
    return "cool" if celsius < 55 else "warm" if celsius < 80 else "hot"


def degrees(celsius, fahrenheit=False):
    return f"{celsius * 9 / 5 + 32:.0f} °F" if fahrenheit else f"{celsius:.0f} °C"


class History:
    """What was seen, for the graphs and the lowest and highest."""

    def __init__(self, longest=30 * 60):
        self.longest = longest
        self.samples = deque()                  # (time, {name: value})
        self.low, self.high = {}, {}

    def add(self, now, values):
        self.samples.append((now, values))
        while self.samples and now - self.samples[0][0] > self.longest:
            self.samples.popleft()
        for name, value in values.items():
            self.low[name] = min(value, self.low.get(name, value))
            self.high[name] = max(value, self.high.get(name, value))

    def series(self, name, seconds, points=60):
        """Up to `points` of (place, value) over the last `seconds`, oldest first; place 1.0 is
        now and 0.0 is `seconds` ago. The highest of each slice is kept, so a short spike
        stays visible. Slices with nothing in them are left out."""
        if not self.samples:
            return []
        start, slots = self.samples[-1][0] - seconds, {}
        for when, values in self.samples:
            if when < start or name not in values:
                continue
            slot = min(points - 1, int((when - start) / seconds * points))
            slots[slot] = max(values[name], slots.get(slot, values[name]))
        return [(k / (points - 1), slots[k]) for k in sorted(slots)]
