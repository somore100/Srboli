# tests/test_dashboard.py - needs a display (xvfb-run -a python3 tests/test_dashboard.py)
# The Dashboard class is taken out of main.py's source (importing main.py would
# configure the real window) and run against the real settings code and a temp
# data folder.
import os, sys, ast, time, tempfile
from unittest.mock import MagicMock
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
import screens.settings_screen as st
from screens.registry import GROUPS, LABELS
from core import dashboard_core as dash

from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.core.window import Window
visited = []
from screens.dashboard_screen import Dashboard as _D

def Dashboard(**kw):
    return _D(open_route=visited.append, version="t", **kw)

from screens.dashboard_screen import row_sizes, EvenRows

def tool_labels(d, include_heads=False):
    """Tile texts in order; the Pinned / Recent tiles are prefixed P: / R:."""
    out, mode = [], ""
    for w in reversed(d._grid.children):
        if isinstance(w, EvenRows):
            pre = {"Pinned": "P:", "Recent": "R:"}.get(mode, "")
            out += [pre + b.text.lstrip("* ") for b in reversed(w.children)]
        elif isinstance(w, Button):
            mode = ""
        elif getattr(w, "text", "").startswith("[b]"):
            mode = w.text[3:-4]
    return out

d = Dashboard(name="dashboard")
d.manager = MagicMock()
assert Window.width >= 700   # tests assume a desktop-sized window
heads = [w.text for w in reversed(d._grid.children) if isinstance(w, Button) and w.text.startswith("[")]
assert heads[0].startswith("[-]  Writing  (4)") and len(heads) == 9, heads
L = [t for t in tool_labels(d) if not t[:2] in ("R:", "P:")]; assert len(L) == len(st.effective_menu_order()), len(L)


# using a tool puts it in Recent after coming back
d._goto("chess"); d._goto("music")
assert visited == ["chess", "music"]
d.on_enter()
labels = tool_labels(d)
assert labels[:2] == ["R:Music Player", "R:Chess"], labels[:3]
print("recent row OK")

# the Settings switch hides the Recent row (and brings it back); history is kept
cfg_ = st.load_settings(); assert cfg_["show_recent"] is True
cfg_["show_recent"] = False; st.save_settings(cfg_)
d.on_enter(); assert not [t for t in tool_labels(d) if t.startswith("R:")], tool_labels(d)[:3]
assert st.load_settings()["recent"][:2] == ["music", "chess"]
cfg_ = st.load_settings(); cfg_["show_recent"] = True; st.save_settings(cfg_)
d.on_enter(); assert tool_labels(d)[:2] == ["R:Music Player", "R:Chess"]
print("recent switch OK")

# collapse a section: its tools disappear, header flips, state survives a new Dashboard
d._toggle_section("fun")
heads = [w.text for w in reversed(d._grid.children) if isinstance(w, Button) and w.text.startswith("[")]
assert [h for h in heads if "Games" in h] == ["[+]  Games  (8)"], heads
assert "Minesweeper" not in tool_labels(d)
d2 = Dashboard(name="d2"); d2.manager = MagicMock()
assert "Minesweeper" not in tool_labels(d2) and "R:Chess" in tool_labels(d2)
d2._toggle_section("fun"); assert "Minesweeper" in tool_labels(d2)
print("collapse + persistence OK")

# search
d2._search.text = "edit"; d2._fill_list()
assert tool_labels(d2) == ["Text Editor", "Srboli Studio"], tool_labels(d2)
d2._search.text = "zzzz"; d2._fill_list()
assert any("No tool matches" in getattr(w, "text", "") for w in d2._grid.children)
d2._search.text = ""; d2._fill_list()
assert "Minesweeper" in tool_labels(d2)
print("search OK")

# unchanged list is not rebuilt (no flash on Back)
before = list(d2._grid.children); d2.on_enter(); assert list(d2._grid.children) == before
print("no rebuild when nothing changed OK")

# hiding a tool in Settings removes it everywhere, including Recent
cfg = st.load_settings(); cfg["hidden"] = ["chess"]; st.save_settings(cfg)
d2.on_enter()
assert not any("Chess" in t for t in tool_labels(d2)), tool_labels(d2)[:5]

# the Settings screen can't wipe the Dashboard's state with a stale copy
stale = st.load_settings()
st.update_dashboard_state(recent=["chess"], collapsed=["media"])
stale["hidden"] = []; st.save_settings(stale)                      # an old copy saved later
now = st.load_settings()
assert now["recent"] == ["chess"] and now["collapsed"] == ["media"] and now["hidden"] == [], now
print("stale Settings copy can't overwrite recents/collapsed OK")

# Settings moves only within a section
sc = st.SettingsScreen(name="s"); time.sleep(0.3)
sc._cfg = st.load_settings()
order0 = list(sc._cfg["order"])
sc._selected = "text_editor"; sc._move_selected(-1)
assert sc._cfg["order"] == order0, "first of a section can't move up"
sc._move_selected(1)
o = sc._cfg["order"]
sec = [r for r in o if r in ("text_editor", "script_mode", "full_editor", "learn")]
assert sec == ["script_mode", "text_editor", "full_editor", "learn"], sec
assert [x for x in o if x not in ("text_editor", "script_mode")] == [x for x in order0 if x not in ("text_editor", "script_mode")], "other tools must not move"
sc._selected = "ai_chat"; sc._move_selected(1); assert sc._cfg["order"] == o, "last of a section can't move down"
print("settings move within section OK")


# pins: toggled, remembered, shown first, survive a stale Settings save
d3 = Dashboard(name="d3"); d3.manager = MagicMock()
d3._toggle_pin("minesweeper"); d3._toggle_pin("learn")
assert tool_labels(d3)[:2] == ["P:Minesweeper", "P:Learn"], tool_labels(d3)[:3]
d3._toggle_pin("minesweeper")
assert tool_labels(d3)[0] == "P:Learn" and st.load_settings()["pinned"] == ["learn"]
stale = st.load_settings(); stale["pinned"] = []; st.save_settings(stale)
assert st.load_settings()["pinned"] == ["learn"]
print("pins OK")

# search by alias, Enter opens the first hit
d3._search.text = "base64"; d3._fill_list()
assert tool_labels(d3) == ["File Converter"], tool_labels(d3)
visited.clear(); d3._open_first_hit(); assert visited == ["converter"]
d3._search.text = ""; d3._fill_list()
print("alias search + Enter OK")

# long press / right click pin; a normal tap opens
from screens.dashboard_screen import ToolButton
calls = []
tb = ToolButton("music", lambda r: calls.append(("open", r)), lambda r: calls.append(("pin", r)), text="x")
tb._released(); assert calls == [("open", "music")]
calls.clear(); tb._long(0); tb._released(); assert calls == [("pin", "music")]
tb._released(); assert calls[-1] == ("open", "music")
print("tool button OK")

# tile text is scaled once (it was sp(sp(14)): huge on a high-density phone)
from kivy.metrics import sp
tiles = [w for w in d3.walk() if isinstance(w, ToolButton)]
assert tiles and all(t.font_size in (sp(14), sp(12)) for t in tiles), {t.font_size for t in tiles}
print("tile font OK")

# ---- moving tools between categories, folded start ---------------------------------------
m3 = [(r, LABELS[r]) for r in ("chess", "text_editor", "music", "backrooms")]
base = {k: [r for r, _l in ms] for k, _t, ms in dash.group_menu(m3, GROUPS)}
assert base["fun"] == ["chess", "backrooms"] and base["media"] == ["music"], base
moved = {k: [r for r, _l in ms] for k, _t, ms in dash.group_menu(m3, GROUPS, {"chess": "media"})}
assert moved["fun"] == ["backrooms"] and moved["media"] == ["chess", "music"] or moved["media"] == ["music", "chess"], moved
assert sorted(moved["media"]) == ["chess", "music"]
toother = {k: [r for r, _l in ms] for k, _t, ms in dash.group_menu(m3, GROUPS, {"music": "other"})}
assert toother["other"] == ["music"] and "media" not in toother, toother
junk = {k: [r for r, _l in ms] for k, _t, ms in dash.group_menu(m3, GROUPS, {"chess": "nowhere"})}
assert junk["fun"] == ["chess", "backrooms"]
assert sum(len(v) for v in moved.values()) == 4          # nothing lost or doubled
assert dash.clean_overrides({"chess": "files", "nope": "files", "backrooms": "zzz", 5: "x"}, ["chess", "backrooms"],
                            dash.all_group_keys(GROUPS)) == {"chess": "files"}
assert dash.clean_overrides(None, ["chess"], ["files"]) == {} and dash.all_group_keys(GROUPS)[-1] == "other"

cfg_ = st.load_settings(); assert cfg_["start_collapsed"] is False and cfg_["group_overrides"] == {}
cfg_["group_overrides"] = {"chess": "writing", "ghost": "files"}; st.save_settings(cfg_)
assert st.load_settings()["group_overrides"] == {"chess": "writing"}
cfg_ = st.load_settings(); cfg_["collapsed"] = []; st.save_settings(cfg_)
st.update_dashboard_state(collapsed=[])
d4 = Dashboard(name="d4"); d4.manager = MagicMock()
heads = [w.text for w in reversed(d4._grid.children) if isinstance(w, Button) and w.text.startswith("[")]
assert any("Writing  (5)" in h for h in heads) and any("Games  (7)" in h for h in heads), heads
cfg_ = st.load_settings(); cfg_["group_overrides"] = {}; cfg_["start_collapsed"] = True; st.save_settings(cfg_)
d5 = Dashboard(name="d5"); d5.manager = MagicMock()
heads = [w.text for w in reversed(d5._grid.children) if isinstance(w, Button) and w.text.startswith("[")]
assert heads and all(h.startswith("[+]") for h in heads), heads
assert "Chess" not in [t for t in tool_labels(d5) if not t.startswith(("R:", "P:"))]
d5._toggle_section("fun")
assert "Chess" in [t for t in tool_labels(d5) if not t.startswith(("R:", "P:"))]
cfg_ = st.load_settings(); cfg_["start_collapsed"] = False; st.save_settings(cfg_)
ssc = st.SettingsScreen(name="s_cat")
ssc._selected = None; ssc._move_category()
assert "Tap a tool" in ssc._status.text
ssc.set_category("chess", "media", "Media")
assert st.load_settings()["group_overrides"] == {"chess": "media"} and "moved to Media" in ssc._status.text
ssc.set_category("chess", None)
assert st.load_settings()["group_overrides"] == {}
ssc._selected = "chess"; ssc._move_category()
ssc._toggle_start_collapsed(None, True); assert st.load_settings()["start_collapsed"] is True
ssc._toggle_start_collapsed(None, False)
ssc._cfg["group_overrides"] = {"chess": "files"}; ssc._reset_defaults(); assert st.load_settings()["group_overrides"] == {}
print("categories OK")

# ---- a short description under each tile (Settings can turn it off) ----------------------
from screens.registry import DESCRIPTIONS
assert set(DESCRIPTIONS) == set(LABELS), set(LABELS) ^ set(DESCRIPTIONS)
assert all(0 < len(t) <= 40 for t in DESCRIPTIONS.values())
cfg_ = st.load_settings(); cfg_["collapsed"] = []; cfg_["start_collapsed"] = False
cfg_["tile_descriptions"] = True; st.save_settings(cfg_); st.update_dashboard_state(collapsed=[])
d5 = Dashboard(name="d5"); d5.manager = MagicMock()
tl = [w for w in d5.walk() if isinstance(w, ToolButton)]
assert tl and all(getattr(t, "desc_label", None) is not None for t in tl)
assert any(t.desc_label.text == DESCRIPTIONS["minesweeper"] for t in tl)
cfg_["tile_descriptions"] = False; st.save_settings(cfg_)
d6 = Dashboard(name="d6"); d6.manager = MagicMock()
assert not any(getattr(t, "desc_label", None) for t in d6.walk() if isinstance(t, ToolButton))
cfg_["tile_descriptions"] = True; st.save_settings(cfg_)
print("descriptions OK")

# rows are even and fill the width (no empty space on the right)
from screens.dashboard_screen import row_sizes, EvenRows
assert row_sizes(7, 6) == [4, 3] and row_sizes(9, 6) == [5, 4] and row_sizes(6, 6) == [6]
assert row_sizes(13, 6) == [5, 4, 4] and row_sizes(1, 6) == [1] and row_sizes(0, 6) == []
from kivy.uix.widget import Widget
from kivy.clock import Clock
g = EvenRows(cols=6, spacing=6, size_hint=(None, None), size=(600, 122))
ws = [Widget(size_hint=(1, None)) for _ in range(7)]
for w in ws: g.add_widget(w)
g.do_layout()
assert abs(ws[3].right - g.right) < 1 and abs(ws[6].right - g.right) < 1, (ws[3].right, ws[6].right)
assert ws[4].y < ws[0].y and ws[4].x == g.x
print("even rows OK")

# the layout settles: it must not keep re-laying itself out (flashing on desktop,
# "too much iteration done before the next frame")
from kivy.base import EventLoop
EventLoop.ensure_window()
runs = [0]
_orig = EvenRows.do_layout
def do_layout(self, *a):
    runs[0] += 1
    _orig(self, *a)
EvenRows.do_layout = do_layout
d7 = Dashboard(name="d7"); d7.manager = MagicMock()
Window.add_widget(d7)
for _ in range(15): EventLoop.idle()
assert runs[0] > 0
runs[0] = 0
for _ in range(10): EventLoop.idle()
assert runs[0] == 0, f"dashboard never settles: {runs[0]} layouts in 10 idle frames"
Window.remove_widget(d7)
EvenRows.do_layout = _orig
print("layout settles OK")

# a newcomer gets "Start here"; Explore, or having used a tool, shows everything
from screens.settings_screen import update_dashboard_state, load_settings
from screens.dashboard_screen import STARTERS
update_dashboard_state(recent=[], pinned=[], onboarded=False)
w = Dashboard(name="w", welcome=True); w.manager = MagicMock()
shown = tool_labels(w)
assert len(shown) == len(STARTERS), shown
w.explore()
assert load_settings()["onboarded"] and len(tool_labels(w)) >= 50, tool_labels(w)
update_dashboard_state(onboarded=False, recent=["chess"])
w2 = Dashboard(name="w2", welcome=True)
assert len(tool_labels(w2)) >= 50
print("start here OK")
