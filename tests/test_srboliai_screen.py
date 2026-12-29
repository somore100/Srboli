# needs a display: xvfb-run -a python3 tests/test_srboliai_screen.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from core import ai_core, srboliai_core as core
from screens.ai_settings import AISettings
from screens.srboliai_popup import SrboliAIPopup

core.engine_for = lambda *a: ("x.tar.gz", "0" * 64, 25)
core.hardware = lambda: (16.0, 8)
pop = SrboliAIPopup()
assert pop.model_id() == "medium" and "To download" in pop.info.text
assert not pop.get_btn.disabled and pop.use_btn.disabled and pop.remove_btn.disabled

def fake_install(mid, progress, cancelled):
    progress("Model", 5e6, 10e6)
    raise core.SrboliAIError("Download cancelled.")
core.install = fake_install
pop.download(); pop.thread.join(5)
for _ in range(5): EventLoop.idle()
assert not pop.busy and pop.status.text == "Download cancelled.", pop.status.text

# closing the window leaves the download running; opening it again shows it
import threading, time
gate = threading.Event()
def slow_install(mid, progress, cancelled):
    progress("Model", 2e6, 10e6)
    while not gate.wait(0.02):
        if cancelled():
            raise core.SrboliAIError("Download cancelled.")
core.install = slow_install
pop.download(); time.sleep(0.1)
pop.dismiss()
assert pop.thread.is_alive(), "closing the window stopped the download"
again = SrboliAIPopup()
assert again.busy and again.model_id() == "medium" and not again.cancel_btn.disabled
assert "goes on" in again.close_btn.text and "Model:" in again.status.text, again.status.text
again.cancel(); again.thread.join(5)
end = time.time() + 5
while again.busy and time.time() < end:
    EventLoop.idle(); time.sleep(0.05)
assert not again.busy and again.status.text == "Download cancelled." and again.cancel_btn.disabled

box = AISettings()
box.use_srboliai("medium")
cfg = ai_core.load()
assert cfg["enabled"] and cfg["provider"] == "srboliai" and cfg["models"]["srboliai"] == "medium"
assert all(cfg["tools"].values()) and box.url.disabled and "never leaves" in box.privacy.text
box.use_srboliai("small")
assert [p["provider"] for p in ai_core.load()["profiles"]].count("srboliai") == 1

# ---- Learn: a close answer gets a second go and keeps what was typed
import json
from kivy.core.window import Window
from core import learn_core as L
from screens.learn_screen import LearnScreen
plan, _ = L.parse_plan(json.dumps({"title": "C", "units": [{"title": "U", "lessons": [
    {"title": "A", "intro": "", "items": [{"type": "type", "q": "Plants make food by?",
                                          "answer": ["photosynthesis"]}]}]}]}))
L.save_plan(plan)
sc = LearnScreen(name="learn")
Window.add_widget(sc)
sc._show_plan(L.load_plan(plan["id"]))
sc._start_lesson(0, 0)
lesson = sc._les
item = lesson["steps"][lesson["pos"]]
sc._input.text = "photosynthsis"
sc._check(item)
assert sc._feedback.text.startswith("Close!") and "photosynthesis" not in sc._feedback.text
assert sc._input.text == "photosynthsis" and not sc._locked and not lesson["records"]
sc._input.text = "photosynthesis"
sc._check(item)
assert sc._feedback.text.startswith("Correct") and lesson["records"][-1]["ok"]
print("srboliai screens OK")
