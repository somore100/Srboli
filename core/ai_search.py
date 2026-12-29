# core/ai_search.py - "which tool do I need?" answered by the AI, for the
# sentences the word search can't place. Only known tools can come back.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
from core import ai_core

SYSTEM = ("You help someone find a tool in an app. Below is the list of tools as "
          "'id: name - what it does'. Reply with ONLY a JSON object "
          '{"tools": ["id", ...]} holding the 3 ids from the list that fit best, the best first. '
          'Use {"tools": []} when nothing fits.\n\n')


def ask(sentence, menu, descriptions, cfg=None):
    """[(route, label)] for the sentence. Raises ai_core.AIError."""
    listing = "\n".join("%s: %s - %s" % (r, l, descriptions.get(r, "")) for r, l in menu)
    shape = {"type": "object", "required": ["tools"], "properties": {"tools": {
        "type": "array", "minItems": 3, "maxItems": 4,
        "items": {"type": "string", "enum": [r for r, _l in menu]}}}}
    out = ai_core.chat(SYSTEM + listing, sentence[:300], cfg, max_tokens=200, tool="search",
                       schema=shape)
    obj = ai_core.extract_json(out)
    ids = obj.get("tools") if isinstance(obj, dict) else None
    ids = [ids] if isinstance(ids, str) else ids
    if not isinstance(ids, list):
        raise ai_core.AIError("The AI's answer wasn't usable. Try other words.")
    labels = dict(menu)
    found = []
    for i in ids:
        if isinstance(i, str) and i in labels and i not in [r for r, _l in found]:
            found.append((i, labels[i]))
    return found[:4]
