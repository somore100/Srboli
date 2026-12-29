# tests/test_ai_screens.py - needs a display (kivy).
# AI is off by default and invisible; the Settings block saves; turning it on
# (provider + tool ticked) shows the File Sorter and Text Editor buttons; the
# editor only changes the text when "Use it" is pressed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
os.environ.setdefault("KIVY_NO_ARGS", "1")
from kivy.config import Config
Config.set("graphics", "width", "1000"); Config.set("graphics", "height", "800")
from kivy.clock import Clock
from core import ai_core
from screens.ai_settings import AISettings
import screens.file_sorter_screen as fsx
import screens.text_editor_screen as tex

# off by default: buttons exist but take no room and can't be touched
fs = fsx.FileSorterScreen(name="fs"); fs.on_pre_enter()
assert fs._ai_btn.height == 0 and fs._ai_btn.disabled and fs._ai_btn.opacity == 0
te = tex.TextEditorScreen(name="te"); te.on_pre_enter()
assert te._ai_row.height == 0 and te._ai_row.disabled

# settings block: greyed while off, saves, test refuses an unfinished form
s = AISettings()
assert not s.master.active and s.body.disabled and s.body.opacity < 1
s.master.active = True
assert not s.body.disabled
assert not ai_core.enabled()                     # on, but no model yet -> still off
s.model.text = "llama3.2"
s.tool_boxes["file_sorter"].active = True
s._save(True)
assert "Saved" in s.status.text
cfg = ai_core.load()
assert cfg["enabled"] and cfg["models"]["ollama"] == "llama3.2"
assert ai_core.enabled("file_sorter") and not ai_core.enabled("text_editor")

# a second AI: its own provider, address, model and key; the first is untouched
s._new()
assert len(s._cfg["profiles"]) == 2 and s.model.text == ""
s.provider.text = ai_core.PROVIDER_LABELS["openai"]
assert s.key_box.height > 0 and s.url.text == ai_core.DEFAULT_URLS["openai"]
s.name.text = "Cloud"; s.model.text = "gpt-x"; s.key.text = "sk-1"
c2 = s._collect()
assert [p["model"] for p in c2["profiles"]] == ["llama3.2", "gpt-x"]
assert c2["profiles"][1]["api_key"] == "sk-1" and c2["profiles"][0]["api_key"] == ""
assert c2["provider"] == "ollama" and c2["models"]["ollama"] == "llama3.2"   # default unchanged
s._make_default()
c3 = s._collect()
assert c3["provider"] == "openai" and c3["models"]["openai"] == "gpt-x" and c3["api_key"] == "sk-1"
# the file sorter uses the local one, everything else the default (cloud)
local_id = c3["profiles"][0]["id"]
s._on_tool_profile("file_sorter", s._labels()[0][0])
s._save(True)
saved = ai_core.load()
assert saved["tool_profiles"] == {"file_sorter": local_id}
assert ai_core.for_tool("file_sorter", saved)["provider"] == "ollama"
assert ai_core.for_tool("text_editor", saved)["provider"] == "openai"
# back to the first AI as default; delete the second
s._pid = local_id; s._refresh_profiles(); s._fill(); s._make_default()
s._pid = c3["profiles"][1]["id"]; s._fill(); s._delete()
assert len(s._cfg["profiles"]) == 1 and s.model.text == "llama3.2" and s.key_box.height == 0
s._delete()
assert len(s._cfg["profiles"]) == 1 and "at least one" in s.status.text
s._save(False)
cfg = ai_core.load()

# now the buttons appear where ticked
fs.on_pre_enter(); te.on_pre_enter()
assert fs._ai_btn.height > 0 and not fs._ai_btn.disabled
assert te._ai_row.height == 0                    # text editor not ticked
cfg["tools"]["text_editor"] = True; ai_core.save(cfg)
te.on_pre_enter()
assert te._ai_row.height > 0 and not te._ai_row.disabled

# AI rule opens in the editor and adds nothing until saved
before = len(fs._rules)
fs._open_ai_rule({"logic": "AND", "conditions": [
    {"field": "name", "op": "contains", "value": "roblox"}],
    "action": {"type": "move", "dest": "/home/videos/roblox"}}, "")
assert len(fs._rules) == before

# text editor: review popup applies only on Use it, and not if text moved on
te._ed.text = "hello wrold"
te._ai_review("hello wrold", "hello world", 0, 11)
assert te._ed.text == "hello wrold"
from kivy.uix.popup import Popup
from kivy.core.window import Window
pops = [w for w in Window.children if isinstance(w, Popup)]
use = pops[0].content.children[0].children[-1]   # row -> first button
assert use.text == "Use it"
te._ed.text = "changed meanwhile"
use.dispatch("on_release")
assert te._ed.text == "changed meanwhile"
te._ed.text = "hello wrold"
te._ai_review("hello wrold", "hello world", 0, 11)
pops = [w for w in Window.children if isinstance(w, Popup)]
pops[0].content.children[0].children[-1].dispatch("on_release")
assert te._ed.text == "hello world", te._ed.text

# Learn: the AI button only exists when the learn tool is ticked
import screens.learn_screen as lsx
ls = lsx.LearnScreen(name="l"); ls._show_home()
def texts(w):
    out = []
    for c in w.walk():
        if getattr(c, "text", None): out.append(c.text)
    return out
assert not any("with AI" in t for t in texts(ls))
cfg = ai_core.load(); cfg["tools"]["learn"] = True; ai_core.save(cfg)
ls._show_home()
assert any("Write a course with AI" in t for t in texts(ls))
ls._ai_course()
# the Ollama guide opens and offers a model
s3 = AISettings()
s3._guide()
from kivy.uix.popup import Popup
from kivy.core.window import Window as W
guide = [w for w in W.children if isinstance(w, Popup) and w.title == "Set up Ollama"]
assert guide and any("Use " in t for t in texts(guide[0]))
# Learn: a wrong typed answer offers "Ask AI", and an accepted answer is not asked again
ls._plan = {"id": "p", "title": "T"}
item = {"type": "type", "q": "Half as decimal?", "answer": ["0.5"], "_first": True}
ls._les = {"ui": 0, "li": 0, "title": "L", "kind": "lesson", "pos": 0, "records": [],
           "correct": 0, "total": 1, "steps": [item]}
ls._show_step(); ls._input.text = "point five"; ls._check(item)
assert ls._grade_btn is not None and len(ls._les["steps"]) == 2
import screens.ai_ui as aiu
aiu.work = lambda fn, done, title="": done(fn(), None)
L = lsx.L
L.ai_grade = lambda it, given, cfg=None: (True, "Same value.")
ls._grade_btn.dispatch("on_release")
assert ls._les["records"][-1]["ok"] and ls._les["correct"] == 1 and len(ls._les["steps"]) == 1
assert "AI accepts" in ls._feedback.text and ls._grade_btn is None
# Learn: "why is this wrong?" adds the AI's explanation under the answer
item2 = {"type": "choice", "q": "Pick", "options": ["a", "b"], "answer": 1, "_first": True}
ls._les = {"ui": 0, "li": 0, "title": "L", "kind": "lesson", "pos": 0, "records": [],
           "correct": 0, "total": 1, "steps": [item2]}
ls._show_step(); ls._pick(item2, 0); ls._check(item2)
assert ls._why_btn is not None
L.ai_why = lambda it, given, cfg=None: "- b is right because reasons."
ls._why_btn.dispatch("on_release")
assert "reasons" in ls._feedback.text and ls._why_btn is None
ls._locked = False; ls._show_step(); ls._skip(item2)
assert ls._why_btn is not None
print("ai screens ok")

# AI Chat screen: picker lists only usable AIs, sending shows both sides, keep toggles
from screens.ai_chat_screen import AIChatScreen
cfg = ai_core.load(); cfg["enabled"] = False; ai_core.save(cfg)
cs = AIChatScreen(name="chat")
assert cs.send_btn.disabled and "off" in cs.status.text
cfg["enabled"] = True
cfg["profiles"] = [ai_core.new_profile("ollama", "Local", model="l1", pid="a"),
                   ai_core.new_profile("openai", "Unfinished", pid="u")]
cfg["active"] = "a"; ai_core.set_view(cfg); ai_core.save(cfg)
cs.refresh_profiles()
assert not cs.send_btn.disabled and len(cs.picker.values) == 1 and "Local" in cs.picker.text
ai_core._http = lambda url, body=None, headers=None, timeout=60: {"message": {"content": "pong"}}
import threading as _th
cs.send("ping")
for t in _th.enumerate():
    if t is not _th.main_thread() and t.daemon:
        t.join(3)
Clock.tick()
assert [m["role"] for m in cs.chat.messages] == ["user", "assistant"] and not cs._busy
assert len(cs.grid.children) == 2
cs.set_keep(True)
from core import ai_chat_core as _C
assert _C.load_state()["messages"][1]["content"] == "pong"
cs.new_chat()
assert cs.chat.messages == [] and _C.load_state()["messages"] == []
print("ai chat screen ok")

# Script Builder: steps, edits remember presets, AI steps arrive, script follows
from screens.script_builder_screen import ScriptBuilderScreen
from core import script_builder_core as SB
sb = ScriptBuilderScreen(name="sb")
assert "no steps" in sb.preview.text
sb.add_step("zip"); sb.add_step("list")
assert [s["action"] for s in sb.steps] == ["zip", "list"] and len(sb.grid.children) == 2
sb.set_value(0, "out", "photos.zip")
assert "photos.zip" in sb.preview.text and sb.presets["zip.out"][0] == "photos.zip"
sb.move(0, 1)
assert [s["action"] for s in sb.steps] == ["list", "zip"]
sb.target_spin.text = "Python"
assert "zipfile" in sb.preview.text and sb.target == "Python"
sb.edit_popup(1, SB.ACTIONS["zip"]["fields"][3])           # opens without error
sb.steps.append(SB.new_step("copy")); sb.edit_popup(2, SB.ACTIONS["copy"]["fields"][3])   # a choice popup
sb.remove(2)
sb.remove(0)
assert len(sb.steps) == 1
# it comes back after a restart
sb2 = ScriptBuilderScreen(name="sb2")
assert len(sb2.steps) == 1 and sb2.target == "Python" and "photos.zip" in sb2.preview.text
# AI button only when ticked
cfg = ai_core.load(); cfg["enabled"] = True; cfg["tools"]["script_builder"] = False; ai_core.save(cfg)
sb2.on_pre_enter(); assert sb2.ai_btn.height == 0
cfg["tools"]["script_builder"] = True; ai_core.save(cfg)
sb2.on_pre_enter(); assert sb2.ai_btn.height > 0
ai_core.chat = lambda *a, **k: '{"steps": [{"action": "delete_old", "values": {"days": 3}}]}'
aiu.work = lambda fn, done, title="": done(fn(), None)
orig_ask = aiu.ask; aiu.ask = lambda title, hint, cb, button="Ask", initial="": cb("delete old tmp")
sb2.ask_ai()
assert sb2.steps[-1]["action"] == "delete_old" and sb2.steps[-1]["values"]["days"] == "3"
assert "Show only" in SB.describe(sb2.steps[-1]) or "Show" in SB.describe(sb2.steps[-1])
sb2.save_script()
assert "Saved:" in sb2.status.text and os.path.exists(sb2.status.text.split("Saved: ")[1])
print("script builder screen ok")
