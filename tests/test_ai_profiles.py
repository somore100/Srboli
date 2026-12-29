# tests/test_ai_profiles.py - several AIs (profiles), no network, no display
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, json, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import ai_core

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

# an old single-provider config becomes profiles
json.dump({"enabled": True, "provider": "openai",
           "urls": {"openai": "https://api.openai.com/v1", "ollama": "http://localhost:11434"},
           "models": {"openai": "gpt-x", "ollama": "llama3.2"}, "api_key": "sk-old",
           "tools": {"learn": True}}, open(ai_core._path(), "w"))
c = ai_core.load()
check("old config migrates", len(c["profiles"]) == 2, c["profiles"])
check("active is the old provider", ai_core.active_profile(c)["provider"] == "openai"
      and c["provider"] == "openai" and c["api_key"] == "sk-old")
local = next(p for p in c["profiles"] if p["provider"] == "ollama")
check("local one keeps no key", local["api_key"] == "" and local["model"] == "llama3.2")
check("enabled still works", ai_core.enabled("learn", c))

# per-tool profile and routing
c["tool_profiles"] = {"learn": local["id"]}
check("tool uses its profile", ai_core.for_tool("learn", c)["provider"] == "ollama")
check("other tools use the default", ai_core.for_tool("text_editor", c)["provider"] == "openai")
sent = []
def fake_http(url, body=None, headers=None, timeout=60):
    sent.append((url, headers or {}))
    return {"message": {"content": "hi"}} if "/api/chat" in url else \
           {"choices": [{"message": {"content": "hi"}}]}
ai_core._http = fake_http
ai_core.chat("s", "u", c, tool="learn")
check("chat went to the local profile", "/api/chat" in sent[-1][0], sent[-1])
ai_core.chat("s", "u", c, tool="text_editor")
check("default went to the cloud with its key",
      "/chat/completions" in sent[-1][0] and sent[-1][1].get("Authorization") == "Bearer sk-old", sent[-1])
ai_core.chat("s", "u", c, profile=local["id"])
check("explicit profile", "/api/chat" in sent[-1][0])

# save / load round trip, bad ids dropped, flat edit wins for the default
c["profiles"].append(ai_core.new_profile("anthropic", "Claude", model="claude-x", api_key="k2"))
c["tool_profiles"]["file_sorter"] = "no-such-id"
check("save", ai_core.save(c))
b = ai_core.load()
check("three profiles back", [p["name"] for p in b["profiles"]][-1] == "Claude" and len(b["profiles"]) == 3)
check("dangling tool profile dropped", "file_sorter" not in b["tool_profiles"] and "learn" in b["tool_profiles"])
b["models"]["openai"] = "gpt-y"                      # older code edits the flat field
ai_core.save(b)
check("flat edit reaches the default profile", ai_core.active_profile(ai_core.load())["model"] == "gpt-y")
print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
