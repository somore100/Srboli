# core/wheel_core.py - the maths of the Wheel of Names (Randomizer Tools > Wheel).
# A slice's size follows its weight, so the picture and the odds always agree: weight 2
# is twice as wide (and twice as likely) as weight 1, weight 0.5 half as wide.
# Angles are degrees, counter-clockwise from 3 o'clock (Kivy's maths convention).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
POINTER = 0.0          # the arrow sits at the right edge, pointing at the wheel


def clean_weight(w, default=1.0):
    try:
        w = float(w)
    except (TypeError, ValueError):
        return default
    return max(0.01, w) if w == w else default        # NaN -> default


def spans(weights):
    """[(start, size)] for each slice; sizes add up to 360."""
    ws = [clean_weight(w) for w in weights]
    total = sum(ws)
    out, a = [], 0.0
    for w in ws:
        size = 360.0 * w / total
        out.append((a, size))
        a += size
    return out


def chances(weights):
    """Each item's chance in percent (what the list shows)."""
    return [round(size / 3.6, 1) for _s, size in spans(weights)]


def pick(weights, r):
    """The index won for a random number r in [0, 1): weighted by slice size."""
    x = max(0.0, min(r, 0.999999)) * 360.0
    sp = spans(weights)
    for i, (start, size) in enumerate(sp):
        if x < start + size:
            return i
    return len(sp) - 1


def index_at(rotation, sp, pointer=POINTER):
    """Which slice is under the arrow when the wheel is turned by `rotation`."""
    if not sp:
        return None
    ang = (pointer - rotation) % 360.0
    for i, (start, size) in enumerate(sp):
        if start <= ang < start + size:
            return i
    return len(sp) - 1


def target_rotation(chosen, sp, jitter=0.0, pointer=POINTER):
    """The rotation (0-360) that puts slice `chosen` under the arrow. `jitter` in
    -1..1 moves the landing point inside the slice (never onto its edge)."""
    start, size = sp[chosen]
    mid = start + size / 2 + max(-1.0, min(1.0, jitter)) * size * 0.35
    return (pointer - mid) % 360.0
