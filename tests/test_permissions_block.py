# needs a display: xvfb-run -a python3 tests/test_permissions_block.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from core import permissions
r = permissions.rows(True, False)
assert [x[0] for x in r] == ["storage", "notify"] and r[0][2] is True and r[1][2] is False
from screens.permissions_block import PermissionsBlock
b = PermissionsBlock()          # off Android: both "allowed" (nothing to ask), no Allow buttons
from kivy.uix.button import Button
assert not [w for row in b.children for w in getattr(row, "children", []) if isinstance(w, Button)]
print("permissions block OK")
assert [x[0] for x in permissions.rows(True, True, False, True)] == ["storage", "notify", "mic", "floating"]
assert permissions.desktop_pages("Windows")[0][2].startswith("ms-settings:") and permissions.desktop_pages("Linux") == []
from screens import permissions_block
assert permissions_block.available() is False        # Linux: nothing to set up
print("permissions rows OK")
