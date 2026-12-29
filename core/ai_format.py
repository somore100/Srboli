# core/ai_format.py - for people who use their own AI, outside Srboli: a text that
# describes what Srboli accepts (copy it into any chat), and checking what comes back.
# Nothing an AI writes is trusted: every field is checked, and file rules arrive OFF.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import os

from core import ai_rules
from core import ai_core
from core import reminders_core as reminders

MAX_ITEMS = 100


def rules_format():
    base = ai_rules.system_prompt()
    start = base.index("Allowed condition fields:")
    end = base.index("\n\nUse only these fields")
    return (
        "Write file-sorting rules for the app Srboli. A rule is: IF conditions THEN one "
        "action. Reply with ONLY a JSON array of rules, no other text. Each rule:\n"
        '{"name":"short name","logic":"AND" or "OR","conditions":[{"field":...,"op":...,'
        '"value":...}],"action":{...}}\n\n' + base[start:end]
        + '\n\nA move or copy action may add "keep_path": true to keep the file\'s folders '
          'below the source folder (below the named folder when the rule says a folder '
          '"is_inside"), and "sidecars": true to take a file\'s matching .txt along.\n'
          "Use only these fields, ops and actions. Folder paths must be full paths."
          "\n\nWhat I want: ")


def reminders_format(today=None):
    today = today or datetime.datetime.now()
    return (
        "Write reminders for the app Srboli. Reply with ONLY a JSON array, no other text. "
        "Each item:\n"
        '{"title":"what to do","due":"YYYY-MM-DDTHH:MM" or null for a plain to-do,'
        '"repeat":"none", "daily" or "weekly","weekdays":[0 = Monday ... 6 = Sunday, only '
        'for weekly],"notes":""}\n'
        f"It is now {today:%A %Y-%m-%d %H:%M}.\n\nWhat I want: ")


def _items(text):
    """The list of objects in an answer (which may have words or ``` around it)."""
    text = (text or "").strip()
    start, stop = text.find("["), text.rfind("]")
    obj = None
    if start >= 0 and (text.find("{") < 0 or start < text.find("{")) and stop > start:
        import json
        try:
            obj = json.loads(text[start:stop + 1])
        except ValueError:
            obj = None
    if obj is None:
        obj = ai_core.extract_json(text)
    if isinstance(obj, dict):
        obj = obj.get("rules") or obj.get("reminders") or [obj]
    return obj[:MAX_ITEMS] if isinstance(obj, list) else []


def parse_rules(text):
    """(rules ready for File Rules, all switched off; notes about what was left out)."""
    rules, notes, items = [], [], _items(text)
    if not items:
        return [], ["No JSON rules were found in that text."]
    for n, item in enumerate(items, 1):
        rule, note = ai_rules.clean_rule(item)
        if rule is None:
            notes.append(f"Rule {n}: {note}")
            continue
        action, given = rule["action"], item.get("action", {})
        if action["type"] in ("move", "copy"):
            action["dest"] = os.path.expanduser(action["dest"])
            if not os.path.isabs(action["dest"]):
                notes.append(f"Rule {n}: the destination must be a full folder path.")
                continue
            for key in ("keep_path", "sidecars"):
                if given.get(key) is True:
                    action[key] = True
        if note:
            notes.append(f"Rule {n}: {note}")
        name = str(item.get("name") or "").strip()[:80]
        rules.append(dict(rule, name=name or ai_rules.fs.auto_rule_name(rule), group="",
                          auto_name=not name, enabled=False, continue_after_match=False))
    return rules, notes


def parse_reminders(text):
    """(new reminders, notes about what was left out)."""
    found, notes, items = [], [], _items(text)
    if not items:
        return [], ["No JSON reminders were found in that text."]
    for n, item in enumerate(items, 1):
        title = str(item.get("title") or "").strip() if isinstance(item, dict) else ""
        if not title:
            notes.append(f"Item {n}: no title.")
            continue
        due = item.get("due") or None
        if due:
            try:
                due = datetime.datetime.fromisoformat(str(due)).strftime("%Y-%m-%dT%H:%M")
            except ValueError:
                notes.append(f"Item {n}: '{due}' is not a date and time.")
                continue
        days = item.get("weekdays")
        days = [d for d in days if isinstance(d, int) and 0 <= d <= 6] if isinstance(days, list) else []
        found.append(reminders.new_reminder(title[:200], due, item.get("repeat", "none"), days,
                                            str(item.get("notes") or "")[:2000]))
    return found, notes
