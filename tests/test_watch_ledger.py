# tests/test_watch_ledger.py - no display needed. F-05: the background watcher must handle each
# file exactly once, retry failures, and survive a damaged state file.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, time, tempfile, shutil
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import app_data
app_data.set_data_dir(tempfile.mkdtemp(), move_old=False)
import core.file_sorter_core as fsc
import core.file_sorter_watch as fsw

FAILS = []
def check(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name + (f" - {info}" if info and not cond else ""))
    if not cond:
        FAILS.append(name)

root = tempfile.mkdtemp()
src, dst = os.path.join(root, "src"), os.path.join(root, "backup")
os.makedirs(src)
def setup(dest):
    fsc.save_ruleset(fsc.LAST_USED_KEY, [{
        "name": "copy", "enabled": True, "logic": "AND",
        "conditions": [{"field": "extension", "op": "is_one_of", "value": "txt"}],
        "action": {"type": "copy", "dest": dest}}])
    fsw.save_config({"enabled": True, "source_folder": src, "recursive": False,
                     "ruleset": fsc.LAST_USED_KEY, "settle_seconds": 1})
old = time.time() - 100
for i in range(8):
    p = os.path.join(src, f"photo{i}.txt")
    open(p, "w").write(f"data {i}")
    os.utime(p, (old, old))
def count(folder):
    return len(os.listdir(folder)) if os.path.isdir(folder) else 0

# 1. a tiny cache must not make files look new again
fsw.PRUNE_AT = 5
setup(dst)
for _ in range(4):
    fsw.scan_once()
check("8 files give exactly 8 copies after 4 polls", count(dst) == 8, count(dst))

# 2. a damaged state file does not duplicate (identical copies are recognised)
open(fsw._p(fsw.STATE_NAME), "w").write('{"half": [1,')
for _ in range(2):
    fsw.scan_once()
check("truncated state file causes no duplicates", count(dst) == 8, count(dst))
check("the damaged file was kept aside", os.path.exists(fsw._p(fsw.STATE_NAME) + ".bad"))

# 3. a failed copy is retried when the drive comes back
blocked = os.path.join(root, "drive")
open(blocked, "w").write("a file where the folder should be")        # makedirs fails: Not a directory
setup(os.path.join(blocked, "bk"))
shutil.rmtree(dst); os.makedirs(dst)
fsw._failures.clear()
open(fsw._p(fsw.STATE_NAME), "w").write("{}")
fsw.scan_once()
check("failed copies are not marked done", not any(
    k for k in fsw._load_state() if k.endswith(".txt")), fsw._load_state())
os.remove(blocked); os.makedirs(blocked)                           # the drive is back
for k in list(fsw._failures):
    fsw._failures[k] = (1, 0)                                      # backoff time has passed
fsw.scan_once()
check("retried and copied after the drive returned", count(os.path.join(blocked, "bk")) == 8,
      count(os.path.join(blocked, "bk")))

# ── F-04: the watch profile is separate from the screen's working rules ──────
watched, other = os.path.join(root, "Downloads"), os.path.join(root, "Desktop")
os.makedirs(watched); os.makedirs(other)
copy_rule = {"name": "copy", "enabled": True, "logic": "AND",
             "conditions": [{"field": "extension", "op": "is_one_of", "value": "txt"}],
             "action": {"type": "copy", "dest": os.path.join(root, "bk2")}}
fsw.commit_profile([copy_rule], watched, True, 5)
def snap():
    return {n: open(fsw._p(n), "rb").read() for n in
            (fsw.CONFIG_NAME, fsc.WATCH_PROFILE_KEY + ".json")}
before = snap()
# what the screen does while you tidy another folder: its own working rules only
fsc.save_ruleset(fsc.LAST_USED_KEY, [dict(copy_rule, action={"type": "delete", "auto_delete": True})])
check("screen edits leave the watch profile byte-identical", snap() == before)
cfg = fsw.load_config()
check("profile points at the watched folder and its own ruleset",
      cfg["source_folder"] == watched and cfg["ruleset"] == fsc.WATCH_PROFILE_KEY and cfg["enabled"], cfg)
fsw.set_enabled(False)
cfg = fsw.load_config()
check("switching off only disables", not cfg["enabled"] and cfg["source_folder"] == watched, cfg)
check("the profile is not listed as a saved ruleset",
      fsc.WATCH_PROFILE_KEY not in fsc.list_rulesets(), fsc.list_rulesets())

print("ALL OK" if not FAILS else f"FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
