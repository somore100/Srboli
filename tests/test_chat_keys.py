# tests/test_chat_keys.py - xvfb-run -a python3 tests/test_chat_keys.py  (kivy screens.)
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys
os.environ["KIVY_NO_ARGS"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from kivy.base import EventLoop
EventLoop.ensure_window()
from screens.ai_chat_screen import ChatInput
from core import ai_core

calls = []
t = ChatInput(multiline=True)
t.on_send = lambda: calls.append("send")
t.on_queue = lambda: calls.append("queue")
t.text = "hi"
t.keyboard_on_key_down(None, (13, "enter"), "\n", [])
t.keyboard_on_key_down(None, (13, "enter"), "\n", ["ctrl"])
t.keyboard_on_key_down(None, (271, "numpadenter"), "\n", [])
assert calls == ["send", "queue", "send"], calls
assert t.text == "hi"                                           # Enter did not add a new line
t.keyboard_on_key_down(None, (13, "enter"), "\n", ["shift"])
assert calls == ["send", "queue", "send"] and t.text == "hi\n", (calls, t.text)   # Shift+Enter: a new line

s = ai_core.strip_thinking
assert s("<think>plan it</think>Hello") == "Hello"
assert s("<|channel>thought\nplan<channel|>Hello") == "Hello"
assert s("no thinking here") == "no thinking here" and s(None) is None
assert s("<think>only thoughts</think>") == "<think>only thoughts</think>"   # never return nothing
print("chat keys OK")
