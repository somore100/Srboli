# core/ai_chat_core.py - the conversation behind the AI Chat screen. No UI, no Kivy.
#
# A Chat holds the messages. send() asks one of the user's AI profiles (the
# profile can change between messages: the whole conversation goes to the new one).
# Long chats are trimmed from the front so a request stays under ai_core.MAX_TEXT.
# Chats live in memory; saving them to the device is a switch the user turns on.
import os

import app_data
from core import ai_core
from core.jsonio import read_json, write_json_atomic

SYSTEM = ("You are a helpful assistant inside the Srboli app. Answer clearly and "
          "briefly. Use short bullet points for explanations. Say so when you are not sure.")
MAX_KEPT = 200                      # messages


def _path():
    return os.path.join(app_data.subdir("config"), "ai_chat.json")


def load_state():
    raw = read_json(_path(), {})
    raw = raw if isinstance(raw, dict) else {}
    msgs = [m for m in raw.get("messages", []) if isinstance(m, dict)
            and m.get("role") in ("user", "assistant", "error")
            and isinstance(m.get("content"), str)] if raw.get("keep") else []
    return {"keep": bool(raw.get("keep")), "messages": msgs[-MAX_KEPT:],
            "profile": raw.get("profile") if isinstance(raw.get("profile"), str) else ""}


def save_state(keep, messages, profile):
    """Writes the chat only when `keep` is on; turning it off wipes the file."""
    try:
        data = {"keep": bool(keep), "profile": profile or "",
                "messages": list(messages)[-MAX_KEPT:] if keep else []}
        write_json_atomic(_path(), data)
        return True
    except Exception:
        return False


ATTACH_ROOM = ai_core.MAX_TEXT - 1500       # what files may use of one request


def read_attachment(path, room=ATTACH_ROOM):
    """(name, text) of a text file, cut to `room` characters. Raises ValueError with
    something to show the user when it isn't text."""
    import os
    try:
        with open(path, "rb") as f:
            data = f.read(room * 4 + 1)
    except OSError as e:
        raise ValueError(f"Couldn't read that file: {e}")
    if b"\x00" in data[:4000]:
        raise ValueError("That is not a text file. Text, code, CSV and similar files work; "
                         "pictures and PDFs can't be sent yet.")
    text = data.decode("utf-8", errors="replace")
    if len(text) > room:
        text = text[:room] + "\n[... the rest of the file was left out ...]"
    return os.path.basename(path), text


def with_files(text, files):
    """The message the AI receives: the question, then each file in a block."""
    parts = [text]
    for name, body in files:
        parts.append(f"File: {name}\n```\n{body}\n```")
    return "\n\n".join(parts)


def shown(message):
    """What the chat window shows for a message (not the file contents)."""
    names = message.get("files")
    if not names:
        return message["content"]
    return message.get("text", "") + ("\n" if message.get("text") else "") + \
        "Attached: " + ", ".join(names)


def window(messages, limit=ai_core.MAX_TEXT):
    """The newest user/assistant messages that fit in `limit` characters (the last
    one is always kept), error notes left out, starting on a user turn."""
    real = [m for m in messages if m["role"] in ("user", "assistant")]
    out, used = [], 0
    for m in reversed(real):
        used += len(m["content"])
        if out and used > limit:
            break
        out.append({"role": m["role"], "content": m["content"]})
    out.reverse()
    while len(out) > 1 and out[0]["role"] != "user":
        out.pop(0)
    return out


class Chat:
    def __init__(self, messages=None):
        self.messages = list(messages or [])

    def clear(self):
        self.messages = []

    def ask(self, text, profile=None, cfg=None, system=SYSTEM, files=()):
        """Add the user's message, ask the AI, add and return its answer. On a
        failure the question stays, an 'error' note is added, and AIError is raised."""
        text = (text or "").strip()
        if not text and not files:
            raise ai_core.AIError("Type a message first.")
        content = with_files(text or "Please look at the attached file.", files)
        msg = {"role": "user", "content": content}
        if files:
            msg["text"], msg["files"] = text, [name for name, _ in files]
        self.messages.append(msg)
        text = content
        try:
            if len(text) > ai_core.MAX_TEXT:
                raise ai_core.AIError(f"That message is too long ({len(text)} characters; "
                                      f"the limit is {ai_core.MAX_TEXT}).")
            reply = ai_core.converse(system, window(self.messages), cfg,
                                     profile=profile or None, max_tokens=2048)
        except ai_core.AIError as e:
            self.messages.append({"role": "error", "content": str(e)})
            raise
        self.messages.append({"role": "assistant", "content": reply})
        return reply

    def retry_text(self):
        """The last question, removed from the chat so it can be sent again (after an error)."""
        while self.messages and self.messages[-1]["role"] == "error":
            self.messages.pop()
        if self.messages and self.messages[-1]["role"] == "user":
            last = self.messages.pop()
            return last.get("text", last["content"]) if last.get("files") else last["content"]
        return ""

    def as_text(self):
        names = {"user": "You", "assistant": "AI", "error": "Problem"}
        return "\n\n".join(f"{names[m['role']]}: {m['content']}" for m in self.messages)
