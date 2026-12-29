# tests/test_custom_presets.py - presets the user makes, and Settings buttons that pass an argument.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import inspect, os, re, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_CONFIG_FILE"] = os.path.join(tempfile.mkdtemp(), "c.json")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import presets

known = {"a", "b", "c", "d"}
cfg = {"hidden": ["b", "zz"], "order": ["c", "a", "b", "d"], "group_overrides": {"a": "dev"}}
saved = presets.capture(cfg)
clean = presets.clean_custom({"  Work  ": saved, "": saved, "bad": 5}, known)
assert list(clean) == ["Work"] and clean["Work"]["hidden"] == ["b"]
other = {"hidden": [], "order": ["a", "b", "c", "d", "e"], "group_overrides": {}}
presets.apply_custom(other, clean["Work"], known)
assert other["order"] == ["c", "a", "b", "d"] and other["hidden"] == ["b"] and other["group_overrides"] == {"a": "dev"}
assert len(presets.clean_custom({str(i): saved for i in range(40)}, known)) == presets.MAX_CUSTOM

if os.environ.get("DISPLAY"):
    from kivy.base import EventLoop
    EventLoop.ensure_window()
    from screens import settings_screen as ss
    scr = ss.SettingsScreen(name="settings")
    scr._select(scr._cfg["order"][0])
    scr._toggle_visible(scr._cfg["order"][0], False)
    hidden = list(scr._cfg["hidden"])
    assert scr.save_preset("  ") == "Give the preset a name."
    assert scr.save_preset("Mine").startswith("Saved")
    assert len(scr._custom_grid.children) == 1
    scr.apply_preset("all", "Power user")
    assert scr._cfg["hidden"] == []
    scr.apply_custom_preset("Mine")
    assert scr._cfg["hidden"] == hidden
    assert ss.load_settings()["custom_presets"]["Mine"]["hidden"] == hidden     # survives a reload
    scr.delete_preset("Mine")
    assert not scr._custom_grid.children and "Mine" not in ss.load_settings()["custom_presets"]
    # a button hands its handler the button: every handler must accept it
    src = inspect.getsource(ss.SettingsScreen.__init__)
    for name in set(re.findall(r'action\(\s*"[^"]*",\s*(?:\n\s*)?self\.(\w+)', src)):
        params = list(inspect.signature(getattr(scr, name)).parameters.values())
        assert any(p.kind is p.VAR_POSITIONAL for p in params) or params, name
print("custom presets: OK")
