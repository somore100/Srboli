# tests/test_ai_chat.py - AI Chat conversation logic (core only, no network)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import ai_core, ai_chat_core as C

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

cfg = ai_core.load()
cfg["enabled"] = True
cfg["profiles"] = [ai_core.new_profile("ollama", "Local", model="l1", pid="a"),
                   ai_core.new_profile("anthropic", "Cloud", model="c1", api_key="k", pid="b")]
cfg["active"] = "a"
ai_core.set_view(cfg)

sent = []
def fake_http(url, body=None, headers=None, timeout=60):
    sent.append((url, body))
    if "/api/chat" in url:
        return {"message": {"content": "local says hi"}}
    return {"content": [{"type": "text", "text": "cloud says hi"}]}
ai_core._http = fake_http

c = C.Chat()
check("first answer from default", c.ask("hello", cfg=cfg) == "local says hi")
check("system prompt went first", sent[-1][1]["messages"][0]["role"] == "system")
check("switch AI mid-chat: whole history goes along",
      c.ask("and now?", profile="b", cfg=cfg) == "cloud says hi"
      and [m["role"] for m in sent[-1][1]["messages"]] == ["user", "assistant", "user"]
      and "/v1/messages" in sent[-1][0] and "system" in sent[-1][1])
check("history kept", [m["role"] for m in c.messages] == ["user", "assistant", "user", "assistant"])

def boom(*a, **k): raise ai_core.AIError("no network")
ai_core._http = boom
try:
    c.ask("again", cfg=cfg); check("error raised", False)
except ai_core.AIError:
    check("error raised", True)
check("error noted, question kept", [m["role"] for m in c.messages][-2:] == ["user", "error"])
check("retry gives the question back", c.retry_text() == "again" and c.messages[-1]["role"] == "assistant")
try:
    c.ask("   ", cfg=cfg); check("empty refused", False)
except ai_core.AIError:
    check("empty refused", True)

long = [{"role": "user", "content": "x" * 5000}, {"role": "assistant", "content": "y" * 5000},
        {"role": "user", "content": "z" * 5000}, {"role": "assistant", "content": "w" * 5000},
        {"role": "error", "content": "oops"}, {"role": "user", "content": "last"}]
w = C.window(long, limit=12000)
check("window trims the oldest, drops errors, ends on the question",
      w[-1]["content"] == "last" and all(m["role"] != "error" for m in w) and w[0]["role"] == "user"
      and len(w) < 5, [m["role"] for m in w])

check("nothing saved by default", C.load_state()["messages"] == [] and C.load_state()["keep"] is False)
C.save_state(True, [{"role": "user", "content": "hi"}], "b")
st = C.load_state()
check("kept when asked", st["keep"] and st["messages"][0]["content"] == "hi" and st["profile"] == "b")
C.save_state(False, [{"role": "user", "content": "hi"}], "b")
check("turning keep off wipes the saved chat", C.load_state()["messages"] == [])
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
