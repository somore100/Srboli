# core/reminder_alarms.py - reminders that ring on a phone with Srboli closed. Android
# wakes java/.../ReminderAlarms.java, which shows the notification itself, so the app
# hands it the next time of each reminder whenever they change. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime
import json

from core import reminders_core as rc


def millis(when):
    return int(when.replace(microsecond=0).timestamp()) * 1000


def entries(reminders, state, now=None):
    """What to set an alarm for: the next time of every reminder that still has one.
    days: bit 0 Monday ... bit 6 Sunday, 0 for a one-time reminder."""
    now = now or datetime.datetime.now()
    out = []
    for r in reminders:
        if not r.get("enabled", True):
            continue
        at = rc.next_occurrence(r, now)         # None: no time, or done
        if at is None:
            continue
        repeat = r.get("repeat", "none")
        if repeat == "none":
            # one already past is for the open app to show, not for a new alarm
            if at <= now or state.get(r["id"], {}).get("last_fired_occurrence") == r["due"]:
                continue
            days = 0
        elif repeat == "daily":
            days = 127
        else:                                   # next_occurrence() said it has weekdays
            start = datetime.datetime.fromisoformat(r["due"]).weekday()
            days = sum(1 << d for d in set(r.get("weekdays", [start])))
        out.append({"id": r["id"], "title": r["title"], "text": r.get("notes") or "Reminder",
                    "at": millis(at), "days": days})
    return out


def _java():
    from jnius import autoclass
    activity = autoclass("org.kivy.android.PythonActivity").mActivity
    return autoclass("org.somore100.srboli.ReminderAlarms"), activity


def sync():
    """Set the alarms to match the saved reminders. Quiet about failing: the open
    app still shows what is due."""
    try:
        alarms, activity = _java()
        alarms.sync(activity, json.dumps(entries(rc.load_reminders(), rc.load_state())))
    except Exception as e:
        print(f"Reminder alarms not set: {e}")


def show(rid, when, title, text):
    """The open app's way to post a reminder's notification, shared with the alarm so
    it appears once. False when it could not be shown."""
    try:
        alarms, activity = _java()
        return bool(alarms.show(activity, rid, millis(when), str(title), str(text)))
    except Exception as e:
        print(f"Reminder not shown: {e}")
        return False
