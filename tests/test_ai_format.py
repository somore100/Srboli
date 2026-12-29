# tests/test_ai_format.py - xvfb-run -a python3 tests/test_ai_format.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json, os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import ai_format as f
from core import file_sorter_core as fs

assert '"keep_path"' in f.rules_format() and 'field "extension"' in f.rules_format()
assert "YYYY-MM-DDTHH:MM" in f.reminders_format()
good = {"name": "Pictures", "logic": "AND",
        "conditions": [{"field": "extension", "op": "is_one_of", "value": ".PNG, txt"}],
        "action": {"type": "move", "dest": "/tmp/out", "keep_path": True}}
relative = dict(good, action={"type": "move", "dest": "out"})
wipe = dict(good, action={"type": "delete", "auto_delete": True})
rules, notes = f.parse_rules("Sure!\n```json\n%s\n```" % json.dumps([good, relative, wipe, {"x": 1}]))
assert len(rules) == 2 and len(notes) >= 2, (rules, notes)
assert rules[0]["action"] == {"type": "move", "dest": "/tmp/out", "keep_path": True}
assert rules[0]["conditions"][0]["value"] == "png,txt" and rules[0]["enabled"] is False
assert rules[1]["action"] == {"type": "delete", "auto_delete": False}     # never silent
assert len(f.parse_rules(json.dumps(good))[0]) == 1                       # one object is fine
assert f.parse_rules("no json here")[0] == []
items = [{"title": "Call", "due": "2027-01-02T09:30", "repeat": "weekly", "weekdays": [1, 9]},
         {"title": "Milk", "due": None}, {"title": ""}, {"title": "Bad", "due": "soon"}]
found, notes = f.parse_reminders(json.dumps(items))
assert [r["title"] for r in found] == ["Call", "Milk"] and len(notes) == 2
assert found[0]["weekdays"] == [1] and found[0]["due"] == "2027-01-02T09:30"

# keeping the folder structure
tmp = tempfile.mkdtemp()
src, dst = os.path.join(tmp, "src"), os.path.join(tmp, "dst")
deep = os.path.join(src, "Jessica", "v1")
os.makedirs(deep)
path = os.path.join(deep, "a.txt")
open(path, "w").write("x")
action = {"type": "copy", "dest": dst, "keep_path": True}
fs.apply_action(path, action, 1, lambda m: None, root=src)
assert os.path.isfile(os.path.join(dst, "Jessica", "v1", "a.txt"))
assert fs.destination_folder(path, action, root=os.path.join(tmp, "other")) == dst
assert fs.destination_folder(path, {"type": "move", "dest": dst}, root=src) == dst
assert "keeping folders" in fs._action_one_liner(action)

from kivy.base import EventLoop
EventLoop.ensure_window()
from kivy.core.window import Window
from screens.file_sorter_screen import FileSorterScreen, RuleEditorPopup
from screens.reminders_screen import RemindersScreen
saved = []
ed = RuleEditorPopup(on_save=saved.append, existing=dict(good, enabled=True), existing_groups=[])
assert ed.keep_path_cb.active and ed._draft()["action"]["keep_path"] is True
sc = FileSorterScreen(name="s"); Window.add_widget(sc)
sc._rules = []
from screens import ai_format_popup
opened = []
real = ai_format_popup.open_popup
ai_format_popup.open_popup = lambda *a: opened.append(real(*a)) or opened[-1]
sc._rules_from_ai()
p = opened[-1].parts
p["box"].text = json.dumps([good]); p["add"].dispatch("on_release")
assert len(sc._rules) == 1 and not sc._rules[0]["enabled"] and "switched OFF" in p["status"].text
rm = RemindersScreen(name="r"); Window.add_widget(rm); rm.on_enter()
n = len(rm._reminders)
rm._from_ai()
p = opened[-1].parts
p["box"].text = json.dumps(items[:2]); p["add"].dispatch("on_release")
assert len(rm._reminders) == n + 2 and "Added 2" in p["status"].text
print("ai format OK")
