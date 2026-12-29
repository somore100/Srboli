# Reminders with the app closed: what is handed to Android's alarms, and that the open
# app posts through the same place, so a reminder never shows twice.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import datetime as dt
import json
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app_data                                               # noqa: E402
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
from core import reminder_alarms as ra                        # noqa: E402
from core import reminders_core as rc                         # noqa: E402

now = dt.datetime(2026, 12, 24, 12, 0)                        # a Thursday


def rem(due, repeat="none", weekdays=None, **more):
    r = rc.new_reminder("Tea", due=due, repeat=repeat, weekdays=weekdays)
    r.update(more)
    return r


later = rem("2026-12-24T18:30")
past = rem("2026-12-24T08:00")
daily = rem("2026-12-01T08:00", "daily")
weekly = rem("2026-12-01T08:00", "weekly", [0, 3])
skipped = [rem(None), rem("2026-12-30T08:00", done=True), rem("2026-12-30T08:00", enabled=False),
           past]
got = {e["id"]: e for e in ra.entries([later, daily, weekly] + skipped, {}, now)}
assert set(got) == {later["id"], daily["id"], weekly["id"]}, got
assert got[later["id"]]["at"] == ra.millis(dt.datetime(2026, 12, 24, 18, 30))
assert got[later["id"]]["days"] == 0 and got[later["id"]]["text"] == "Reminder"
assert got[daily["id"]]["at"] == ra.millis(dt.datetime(2026, 12, 25, 8, 0))
assert got[daily["id"]]["days"] == 127
assert got[weekly["id"]]["at"] == ra.millis(dt.datetime(2026, 12, 28, 8, 0))       # Monday
assert got[weekly["id"]]["days"] == 0b0001001
assert ra.entries([later], {later["id"]: {"last_fired_occurrence": later["due"]}}, now) == []

calls = []


class Alarms:
    def sync(self, activity, text):
        calls.append(("sync", json.loads(text)))

    def show(self, activity, rid, at, title, text):
        calls.append(("show", rid, at, title, text))
        return True


jnius = types.ModuleType("jnius")
jnius.autoclass = lambda name: (Alarms() if name.endswith("ReminderAlarms")
                                else types.SimpleNamespace(mActivity="activity"))
sys.modules["jnius"] = jnius

rc.AFTER_SAVE.append(ra.sync)
due = rem("2099-01-01T08:00")
rc.save_reminders([due])                                      # saving sets the alarms
assert calls[-1][0] == "sync" and [e["id"] for e in calls[-1][1]] == [due["id"]]

rc.save_reminders([daily])
when = dt.datetime.now()
assert rc.fire_due(lambda title, text, rid, at: ra.show(rid, at, title, text),
                   now=when, details=True) == (1 if when.time() >= dt.time(8, 0) else 0)
if when.time() >= dt.time(8, 0):                              # the alarm's own time, to the ms
    assert calls[-1][1:3] == (daily["id"], ra.millis(dt.datetime.combine(when.date(), dt.time(8, 0))))
rc.AFTER_SAVE.clear()
print("reminder alarms: OK")
