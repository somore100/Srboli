# tests/test_android_orientation.py - python3 tests/test_android_orientation.py  (no Kivy)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import android_orientation as ao

assert ao.FULL_USER == 13
assert ao.follow_phone_rotation() is False          # no jnius here: harmless

calls = []
class _Act:
    def getRequestedOrientation(self): return 6      # what a fullSensor-style build reports
    def setRequestedOrientation(self, v): calls.append(v)
jn = types.ModuleType("jnius")
jn.autoclass = lambda name: types.SimpleNamespace(mActivity=_Act())
an = types.ModuleType("android"); rn = types.ModuleType("android.runnable")
rn.run_on_ui_thread = lambda f: f
sys.modules.update({"jnius": jn, "android": an, "android.runnable": rn})
logs = []
assert ao.follow_phone_rotation(logs.append) is True
assert calls == [13], calls
assert "6 -> 13" in logs[-1], logs
print("android orientation OK")
