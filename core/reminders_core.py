# core/reminders_core.py — reminder/to-do data model + scheduling logic.
#
# Kivy-free (like file_sorter_core.py) so the daemon's scheduler and the
# Reminders screen share exactly one implementation of "is this due yet".
#
# Two files on disk, both under app_data.subdir("reminders"):
#   reminders.json        the reminders themselves — source of truth,
#                         edited by the UI, read (never written) by the
#                         daemon's scheduler.
#   reminders_state.json  daemon-owned: when each reminder last fired, so
#                         a restart doesn't re-fire something already
#                         shown, and a repeating reminder fires once per
#                         occurrence rather than once per scheduler tick.
#
# A reminder with no due date is a plain to-do: it never fires a
# notification, "done" just checks it off. A reminder with a due date
# and repeat "none" fires once, whenever due passes (including well
# after the fact, if the daemon wasn't running — better late than
# never for something you were reminded to do once). "daily" / "weekly"
# fire at the same time of day going forward; only *today's* occurrence
# is ever caught up on restart, so a daemon that was off for three days
# doesn't fire three backlogged notifications for a daily reminder.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import re
import json
import uuid
import random
import datetime
import threading

import app_data
from core.jsonio import read_json, write_json_atomic

REMINDERS_DIR = "reminders"
REMINDERS_FILE = "reminders.json"
STATE_FILE = "reminders_state.json"
REPEATS = ("none", "daily", "weekly")
SCHEDULE_INTERVAL = 20        # seconds between scheduler polls (daemon)


def _dir():
    return app_data.subdir(REMINDERS_DIR)


def _atomic_write_json(path, data):
    write_json_atomic(path, data)


def _read_json(path, default):
    return read_json(path, default)


# ── CRUD (source-of-truth file) ─────────────────────────────────────────────
def load_reminders():
    data = _read_json(os.path.join(_dir(), REMINDERS_FILE), [])
    return data if isinstance(data, list) else []


AFTER_SAVE = []        # called once reminders are saved (a phone resets its alarms)


def save_reminders(reminders):
    _atomic_write_json(os.path.join(_dir(), REMINDERS_FILE), reminders)
    for fn in AFTER_SAVE:
        fn()


def new_reminder(title, due=None, repeat="none", weekdays=None, notes=""):
    """due: ISO datetime string ("YYYY-MM-DDTHH:MM") or None for a plain
    to-do with no notification. weekdays: list of 0=Monday..6=Sunday,
    only meaningful when repeat == "weekly"."""
    return {
        "id": f"r_{uuid.uuid4().hex[:12]}",
        "title": title,
        "notes": notes or "",
        "due": due,
        "repeat": repeat if repeat in REPEATS else "none",
        "weekdays": sorted(set(weekdays or [])),
        "enabled": True,
        "done": False,
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
    }


# ── several times, and surprises ─────────────────────────────────────────────
def parse_times(text):
    """"9, 14:30, 2:00 pm" -> sorted times, or None when any part isn't a time.
    Without am / pm it is the 24-hour clock."""
    out = set()
    for part in str(text).replace(";", ",").split(","):
        m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(?:([ap])\.?(?:m\.?)?)?\s*",
                         part.lower())
        if not m:
            return None
        hour, minute, half = int(m[1]), int(m[2] or 0), m[3]
        if half:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + (12 if half == "p" else 0)
        if hour > 23 or minute > 59:
            return None
        out.add(datetime.time(hour, minute))
    return sorted(out)


SURPRISE_MAX = 50


def surprise(title, count, minutes, notes="", now=None, rand=random):
    """`count` one-time reminders at different random minutes within the next `minutes`.
    They share "surprise" (the group), so a list can show them without the times."""
    now = (now or datetime.datetime.now()).replace(second=0, microsecond=0)
    count = max(1, min(int(count), int(minutes), SURPRISE_MAX))
    group = f"s_{uuid.uuid4().hex[:12]}"
    until = (now + datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")
    out = []
    for m in sorted(rand.sample(range(1, int(minutes) + 1), count)):
        due = (now + datetime.timedelta(minutes=m)).isoformat(timespec="seconds")
        r = new_reminder(title, due=due, notes=notes)
        r.update(surprise=group, until=until)
        out.append(r)
    return out


# ── daemon-owned runtime state ───────────────────────────────────────────────
def load_state():
    data = _read_json(os.path.join(_dir(), STATE_FILE), {})
    return data if isinstance(data, dict) else {}


def save_state(state):
    _atomic_write_json(os.path.join(_dir(), STATE_FILE), state)


def mark_fired(reminder, state, when):
    """Record in `state` (in place) that `reminder` fired at `when`
    (a datetime) — its current occurrence for "none", or today's date
    for a repeating one."""
    entry = state.setdefault(reminder["id"], {})
    if reminder.get("repeat", "none") == "none":
        entry["last_fired_occurrence"] = reminder.get("due")
    else:
        entry["last_fired_date"] = when.date().isoformat()
    entry["last_fired_at"] = when.isoformat(timespec="seconds")


def prune_state(reminders, state):
    """Drop state entries for reminders that no longer exist, so a
    deleted-then-recreated reminder (new id) starts fresh, and the state
    file doesn't grow forever."""
    live = {r["id"] for r in reminders}
    for rid in list(state.keys()):
        if rid not in live:
            del state[rid]


# ── scheduling ───────────────────────────────────────────────────────────────
def _parse_due(due):
    return datetime.datetime.fromisoformat(due)


def scan_due(reminders, state, now=None):
    """Reminders that should fire right now, given what's already fired
    (per `state`). Pure function of its inputs — the daemon supplies the
    real clock and real files; tests supply their own of both."""
    now = now or datetime.datetime.now()
    due_now = []
    for r in reminders:
        if not r.get("enabled", True) or not r.get("due") or r.get("done"):
            continue
        try:
            due = _parse_due(r["due"])
        except (ValueError, TypeError):
            continue
        repeat = r.get("repeat", "none")
        entry = state.get(r["id"], {})

        if repeat == "none":
            if due <= now and entry.get("last_fired_occurrence") != r["due"]:
                due_now.append(r)
            continue

        if repeat == "weekly" and now.weekday() not in set(r.get("weekdays", [])):
            continue
        scheduled_today = datetime.datetime.combine(now.date(), due.time())
        if due > now:
            continue                                  # a repeat starts at its start date
        if (scheduled_today <= now
                and entry.get("last_fired_date") != now.date().isoformat()):
            due_now.append(r)
    return due_now


def next_occurrence(reminder, after=None):
    """The occurrence this reminder is (or was) due at, from `after`
    onward. None only when there truly isn't one: no due date, or a
    completed one-time reminder. An overdue, not-yet-done one-time
    reminder still returns its (past) due time — it's overdue, not
    gone; scan_due() will fire it and describe_next() will say so."""
    after = after or datetime.datetime.now()
    if not reminder.get("due") or reminder.get("done"):
        return None
    try:
        due = _parse_due(reminder["due"])
    except (ValueError, TypeError):
        return None
    repeat = reminder.get("repeat", "none")

    if repeat == "none":
        return due

    time_of_day = due.time()
    if due > after:
        after = due                                   # nothing before the start date
    if repeat == "daily":
        candidate = datetime.datetime.combine(after.date(), time_of_day)
        if candidate < after:
            candidate += datetime.timedelta(days=1)
        return candidate

    if repeat == "weekly":
        weekdays = sorted(set(reminder.get("weekdays", [due.weekday()])))
        if not weekdays:
            return None
        for delta in range(8):
            d = after.date() + datetime.timedelta(days=delta)
            if d.weekday() in weekdays:
                candidate = datetime.datetime.combine(d, time_of_day)
                if candidate >= after:
                    return candidate
    return None


_WEEKDAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


_MONTH_SHORT = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _fmt_month_day_time(dt):
    # %-d (no leading zero) is a glibc/Linux strftime extension; Windows
    # uses %#d instead. Building it by hand keeps this working on both.
    return f"{_MONTH_SHORT[dt.month - 1]} {dt.day}, {dt.strftime('%H:%M')}"


def describe_next(reminder, now=None):
    """One-line, human-facing description of when a reminder is next
    due, for the Reminders screen's list — "Overdue", "Today 14:30",
    "Tomorrow 09:00", "Mon 09:00", "No due date", "Done"."""
    now = now or datetime.datetime.now()
    if not reminder.get("due"):
        return "Done" if reminder.get("done") else "To-do — no due date"
    nxt = next_occurrence(reminder, now)
    if nxt is None:
        return "Done"
    if reminder.get("repeat", "none") == "none" and nxt < now:
        return f"Overdue — was due {_fmt_month_day_time(nxt)}"
    if nxt.date() == now.date():
        return f"Today {nxt.strftime('%H:%M')}"
    if nxt.date() == now.date() + datetime.timedelta(days=1):
        return f"Tomorrow {nxt.strftime('%H:%M')}"
    if (nxt.date() - now.date()).days < 7:
        return f"{_WEEKDAY_SHORT[nxt.weekday()]} {nxt.strftime('%H:%M')}"
    return _fmt_month_day_time(nxt)


def sort_key(reminder, now=None):
    """Key for ordering the Reminders list: pending items with a due
    date first (soonest first), then plain to-dos, then done items
    last."""
    now = now or datetime.datetime.now()
    if reminder.get("done") and not reminder.get("due"):
        return (2, 0)
    if not reminder.get("due"):
        return (1, 0)
    nxt = next_occurrence(reminder, now)
    if nxt is None:
        return (2, 0)
    return (0, nxt.timestamp())


# ── firing ───────────────────────────────────────────────────────────────────
SERVICE_GRACE = 90      # seconds the background service gets before the open app steps in
_firing = threading.Lock()


def _due_now(reminder, now):
    """The time of the occurrence that is due now."""
    due = _parse_due(reminder["due"])
    if reminder.get("repeat", "none") != "none":
        due = datetime.datetime.combine(now.date(), due.time())
    return due


def _overdue_by(reminder, now):
    """Seconds since that time."""
    return (now - _due_now(reminder, now)).total_seconds()


def fire_due(send, now=None, late_by=0, details=False):
    """Send what is due through send(title, message) and remember it. Returns how many.
    A reminder whose send returns False was not shown: it stays due and is tried again.
    late_by: only those overdue by at least this many seconds.
    details: send also gets the reminder's id and the time it was due."""
    if not _firing.acquire(blocking=False):
        return 0            # the last run is still sending: these would be shown twice
    try:
        now = now or datetime.datetime.now()
        reminders = load_reminders()
        sent = 0
        for r in scan_due(reminders, load_state(), now):
            if late_by and _overdue_by(r, now) < late_by:
                continue
            more = (r["id"], _due_now(r, now)) if details else ()
            if send(r["title"], r.get("notes") or "Reminder", *more) is False:
                continue
            # saved one at a time, on a fresh read: closing now repeats nothing
            state = load_state()
            mark_fired(r, state, now)
            prune_state(reminders, state)
            save_state(state)
            sent += 1
        return sent
    finally:
        _firing.release()


def service_has_it():
    """True when the background service is running and fires reminders itself. May take
    a moment: not for the screen's thread."""
    from core import daemon_ipc, service_config
    return service_config.is_allowed("reminders") and daemon_ipc.is_running()
