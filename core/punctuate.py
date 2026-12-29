# core/punctuate.py - make dictated words read like writing: capital letters,
# full stops and question marks at each pause, and spoken punctuation ("comma",
# "question mark", "new line"). No Kivy. Recognisers that already punctuate
# (Android with formatting) keep what they wrote.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import re

SPOKEN = [("question mark", "?"), ("exclamation mark", "!"), ("exclamation point", "!"),
          ("full stop", "."), ("period", "."), ("comma", ","), ("semicolon", ";"),
          ("colon", ":"), ("new paragraph", "\n\n"), ("new line", "\n")]
QUESTION_WORDS = {"what", "why", "how", "when", "where", "who", "whom", "whose", "which",
                  "is", "are", "was", "were", "can", "could", "do", "does", "did", "will",
                  "would", "should", "shall", "may", "might", "have", "has", "am"}
ENDINGS = ".!?"
PAUSES = "pauses"           # auto, and a sentence left hanging ends in "..."
HANGING = {"and", "but", "or", "so", "because", "then", "um", "uh", "like", "although",
           "if", "well"}
_BREAK = re.compile(r"(\n+)")


def _speak(text):
    for words, mark in SPOKEN:
        text = re.sub(rf"\s*\b{words}\b[ \t]*", mark if mark.startswith("\n") else mark + " ",
                      text, flags=re.I)
    return text


def _line(line, capital, pauses=False):
    """One line: trimmed, a capital where a sentence starts, an ending mark."""
    line = line.strip()
    if not line:
        return line
    line = re.sub(r"\bi\b(?!['.])", "I", line)
    line = re.sub(r"\bi'(m|ll|d|ve)\b", lambda m: "I'" + m.group(1), line)
    line = re.sub(r"([.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), line)
    if capital:
        line = line[0].upper() + line[1:]
    if pauses:
        bare = line.rstrip(".,;: ")
        last = bare.rsplit(" ", 1)[-1].lower()
        if last in HANGING:
            return bare + "..."
    if line[-1] not in ENDINGS + ",;:":
        first = re.match(r"[A-Za-z']+", line.rsplit(",", 1)[-1].strip())
        line += "?" if first and first.group(0).lower() in QUESTION_WORDS else "."
    return line


def punctuate(words, before="", auto=True):
    """`words` as recognised, to put after the text `before`. auto may be PAUSES."""
    text = _speak(words or "")
    if not auto:
        return text.strip(" ") if "\n" not in text else text
    tail = before.rstrip(" \t")
    capital = not tail or tail[-1] in ENDINGS + "\n"
    if auto == PAUSES and tail.endswith("..."):
        capital = False                     # the same sentence goes on
    out = []
    for part in _BREAK.split(text):
        if "\n" in part:
            out.append(part)
            capital = True
            continue
        done = _line(part, capital, auto == PAUSES)
        if done:
            capital = done[-1] in ENDINGS and not done.endswith("...")
        out.append(done)
    return "".join(out)
