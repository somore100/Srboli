# tests/test_wheel_core.py - Wheel of Names maths (no display needed).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import wheel_core as wc

sp = wc.spans([1, 2, 1])
assert [round(z) for _s, z in sp] == [90, 180, 90], sp          # weight 2 = twice as wide
assert sp[1][0] == 90 and abs(sum(z for _s, z in sp) - 360) < 1e-9
assert [round(z, 1) for _s, z in wc.spans([1, 0.1])] == [327.3, 32.7]   # 0.1 is a thin slice
assert wc.chances([1, 1.5, 1.5]) == [25.0, 37.5, 37.5]
assert wc.clean_weight(0) == 0.01 and wc.clean_weight(-3) == 0.01 and wc.clean_weight("x") == 1.0
assert wc.clean_weight(float("nan")) == 1.0
# pick follows the slices
assert wc.pick([1, 2, 1], 0.0) == 0 and wc.pick([1, 2, 1], 0.3) == 1 and wc.pick([1, 2, 1], 0.99) == 2
random.seed(1)
wins = [0, 0]
for _ in range(20000):
    wins[wc.pick([1, 3], random.random())] += 1
assert 0.72 < wins[1] / 20000 < 0.78, wins
# the slice under the arrow is the one picked, wherever it lands inside it
for chosen in range(3):
    for j in (-1, -0.5, 0, 0.5, 1):
        rot = wc.target_rotation(chosen, sp, j) + 360 * 5
        assert wc.index_at(rot, sp) == chosen, (chosen, j, rot)
assert wc.index_at(0, sp) == 0 and wc.index_at(-100, sp) == 1 and wc.index_at(0, []) is None
print("wheel core OK")
