# tests/test_ai_attach.py - files sent along with a chat message.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data
app_data._APP_DIR = tempfile.mkdtemp()
from core import ai_chat_core as C

with tempfile.TemporaryDirectory() as tmp:
    good = os.path.join(tmp, "notes.txt"); open(good, "w").write("alpha\nbeta\n")
    binary = os.path.join(tmp, "pic.png"); open(binary, "wb").write(b"\x89PNG\0\0\0")
    big = os.path.join(tmp, "big.txt"); open(big, "w").write("x" * 50000)
    name, text = C.read_attachment(good)
    assert name == "notes.txt" and text == "alpha\nbeta\n"
    try:
        C.read_attachment(binary); raise AssertionError
    except ValueError as e:
        assert "not a text file" in str(e)
    assert len(C.read_attachment(big, 1000)[1]) < 1100
    sent = []
    C.ai_core.converse = lambda system, msgs, *a, **k: sent.append(msgs) or "ok"
    chat = C.Chat()
    chat.ask("Summarise", files=[(name, text)])
    last = sent[0][-1]["content"]
    assert "Summarise" in last and "File: notes.txt" in last and "alpha" in last
    m = chat.messages[0]
    assert C.shown(m) == "Summarise\nAttached: notes.txt" and "alpha" not in C.shown(m)
    def boom(*a, **k): raise C.ai_core.AIError("down")
    C.ai_core.converse = boom
    try:
        chat.ask("again", files=[(name, text)])
    except C.ai_core.AIError:
        pass
    assert chat.retry_text() == "again"      # not the file's contents
print("ai attach: OK")
