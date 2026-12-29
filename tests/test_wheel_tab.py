# tests/test_wheel_tab.py - Wheel of Names lives in Randomizer Tools as the Wheel tab.
# Needs a display (Kivy).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screens.randomizer import UtilityToolsScreen
from screens import registry

rs = UtilityToolsScreen(name="random_tools")
assert rs.wheel_panel is None                    # built only when opened
assert rs.show_tab("wheel") and rs.wheel_panel is not None
w = rs.wheel_panel
w._name_input.text = "Ana"; w._add_name()
w._name_input.text = "Bo"; w._add_name()
assert len(w.wheel.items) == 2, w.wheel.items
w._switch_mode("numbers"); assert w._num_row.parent is w and w._add_row.parent is None
w._num_min.text, w._num_max.text = "1", "5"; w._fill_numbers()
assert [i["name"] for i in w.wheel.items] == ["1", "2", "3", "4", "5"], w.wheel.items
w._switch_mode("names"); assert w._add_row.parent is w and w._num_row.parent is None
assert rs.show_tab("dice") and rs.show_tab("history") and not rs.show_tab("nope")
routes = [r for r, _m, _c in registry.SCREENS]
assert "spin" not in routes and "wheel" in registry.ALIASES["random_tools"]
print("wheel tab OK")
# weights change the slice size, and the arrow's slice is the winner
w.wheel.clear(); w._refresh_list()
w._name_input.text = "Big"; w._weight_input.text = "3"; w._add_name()
w._name_input.text = "Small"; w._weight_input.text = "1"; w._add_name()
assert "75% chance" in w._list_grid.children[-1].children[-1].text
w.wheel.rotation_angle = -100          # 100 deg is inside Big's slice (0-270)
assert w.wheel.get_selected_index() == 0
w.wheel.rotation_angle = -300
assert w.wheel.get_selected_index() == 1
w.wheel.size = (400, 300); w.wheel.pos = (0, 0); w.wheel.redraw()
print("wheel weights OK")
