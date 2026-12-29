# AI providers, local models, long chats, feedback files.
# needs a display: xvfb-run -a python3 tests/test_dec21b.py
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json, os, sys, tempfile
os.environ["KIVY_NO_ARGS"] = "1"
os.environ["SRBOLI_DATA_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kivy.base import EventLoop
EventLoop.ensure_window()
from core import ai_core, ai_chat_core as C, local_ai, srboliai_core

def cfg_for(url, key="", **opts):
    cfg = ai_core.load()
    pr = ai_core.new_profile("openai", "t", url, "m", key, "x"); pr.update(opts)
    cfg["profiles"], cfg["active"] = [pr], "x"
    return ai_core.set_view(cfg)

assert ai_core.problem(cfg_for("http://localhost:1234/v1")) is None          # LM Studio: no key
assert ai_core.problem(cfg_for("http://192.168.1.20:1234/v1")) is None
assert ai_core.problem(cfg_for("https://api.example.com/v1"))                # elsewhere: key
assert ai_core.problem(cfg_for("http://api.example.com/v1", "k"))            # and https

sent = []
def fake(url, body=None, headers=None, timeout=60):
    sent.append((url, body, headers))
    if url.endswith("/models"):
        return {"data": [{"id": "b"}, {"id": "a"}]}
    return {"choices": [{"message": {"content": "SUM" if "Summarize" in body["messages"][0]["content"] else "ok"}}]}
ai_core._http = fake
cfg = cfg_for("http://localhost:1234/v1", temperature=0.9, context=4000, max_tokens=500)
assert ai_core.list_models(cfg) == ["a", "b"]
ai_core.converse("s", [{"role": "user", "content": "hi"}], cfg)
assert sent[-1][1]["temperature"] == 0.9 and "Authorization" not in sent[-1][2]
assert ai_core.history_budget(cfg) == 10500

# saved options survive a reload
assert ai_core.save(cfg) and ai_core.load()["profiles"][0]["context"] == 4000

# a long chat is summarized, not cut
chat = C.Chat()
for i in range(8):
    chat.ask(f"question {i} " + "x" * 3000, cfg=cfg)
assert chat.summary == "SUM" and 0 < chat.summarized < len(chat.messages)
assert "SUM" in sent[-1][1]["messages"][0]["content"] and sent[-1][1]["max_tokens"] == 500
assert len(chat.messages) == 16                                  # nothing removed from the screen
C.save_state(True, chat.messages, "x", chat.summary, chat.summarized)
st = C.load_state(); assert st["summary"] == "SUM" and st["summarized"] == chat.summarized

# on a phone: no AI "on this computer", and the untouched Ollama entry is replaced
names = [n for n, _p, _u in ai_core.local_presets(True)]
assert names == ["LM Studio (on your computer)", "Ollama (on your computer)"]
old = ai_core.new_profile("ollama", pid="a")
assert ai_core.off_the_phone(old)["provider"] == "openai" and ai_core.off_the_phone(old)["id"] == "a"
mine = ai_core.new_profile("ollama", url="http://192.168.1.5:11434", pid="b")
assert ai_core.off_the_phone(mine) is mine

# local apps and files
assert local_ai.find_servers(lambda p, u: ["llm", "text-embed"] if ":1234" in u else None) == \
    [("LM Studio", "openai", "http://localhost:1234/v1", ["llm"])]
home = tempfile.mkdtemp(); d = os.path.join(home, ".lmstudio", "models", "a", "b"); os.makedirs(d)
for n in ("chat.gguf", "mmproj-x.gguf", "notes.txt"):
    open(os.path.join(d, n), "wb").write(b"12345")
files = local_ai.find_files(home)
assert [os.path.basename(p) for p, _s in files] == ["chat.gguf"]
assert srboliai_core.model_path(files[0][0]) == files[0][0] and "chat.gguf" in srboliai_core.label(files[0][0])

# feedback files
from feedback_kit import FeedbackConfig, Report, send_report
from feedback_kit import transport
from PIL import Image
pic = os.path.join(home, "p.png"); Image.new("RGB", (3000, 2000), "red").save(pic)
got = []
class Reply:
    status = 200
    def __init__(self, text): self.text = text
    def read(self, n): return self.text
    def __enter__(self): return self
    def __exit__(self, *a): return False
def urlopen(answer):
    return lambda req, timeout: (got.append(json.loads(req.data)), Reply(answer))[1]
conf = FeedbackConfig("Srboli", "1", "a@b.c", "https://relay.example/x")
report = Report(title="title", description="a description here", files=[pic])
transport.urllib.request.urlopen = urlopen(b'{"ok":true,"attached":1}')
r = send_report(conf, report)
assert r.ok and "not the files" not in r.message and got[-1]["attachments"][0]["name"] == "p.jpg"
transport.urllib.request.urlopen = urlopen(b'{"ok":true}')
assert "not the files" in send_report(conf, report).message

from screens.feedback_popup import FeedbackPopup
pop = FeedbackPopup(cfg=conf); pop.add_file(pic); pop.add_file(pic)
assert pop._report().files == [pic]

from screens.ai_settings import AISettings
s = AISettings()
n = len(s._cfg["profiles"])
s.preset.text = "LM Studio (this computer)"
assert len(s._cfg["profiles"]) == n + 1 and s.url.text == "http://localhost:1234/v1"
s.opts["temperature"].text = "1,5"; s._store()
assert s._prof()["temperature"] == 1.5
s.use_local("LM Studio", "openai", "http://localhost:1234/v1", "qwen")
assert s.model.text == "qwen"
print("dec 21b OK")
