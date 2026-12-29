# The optional home screen that starts with just the search box.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["KIVY_NO_ARGS"] = "1"
if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
    print("search start: skipped (needs a display)")
    sys.exit(0)
import app_data                                          # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from kivy.uix.button import Button                       # noqa: E402
import screens.settings_screen as st                     # noqa: E402
from screens.dashboard_screen import Dashboard, TileGrid  # noqa: E402


def tiles(d):
    return [b.route for w in d._grid.children if isinstance(w, TileGrid) for b in w.children]


def buttons(d):
    return [w.text for w in d._grid.children if isinstance(w, Button)]


cfg = st.load_settings()
assert cfg["start_search"] is False                      # off unless asked for
cfg["start_search"] = True
cfg["recent"] = ["drawing"]
st.save_settings(cfg)
st.update_dashboard_state(recent=["drawing"])
d = Dashboard(open_route=lambda r: None, version="t", welcome=True)
assert d._search.hint_text == "What do you want to do?"
assert tiles(d) == ["drawing"] and any(t.startswith("Show all") for t in buttons(d))
d._search.text = "make a photo smaller"
d._fill_list()
assert "image_tools" in tiles(d)
d._search.text = ""
d._fill_list()
assert tiles(d) == ["drawing"]
d.show_all()
assert len(tiles(d)) > 30
d.on_pre_enter()                                         # coming back keeps them shown
assert len(tiles(d)) > 30
cfg = st.load_settings()
cfg["start_search"] = False
st.save_settings(cfg)
d.on_pre_enter()
assert d._search.hint_text.startswith("Search tools") and len(tiles(d)) > 30
print("search start: OK")
