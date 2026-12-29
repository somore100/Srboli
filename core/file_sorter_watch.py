# core/file_sorter_watch.py - background folder watcher for File Sorter.
#
# Kivy-free (the daemon never imports Kivy). Reads a small config file the
# File Sorter screen writes, and every poll applies the saved rules to the
# watched folder using the same engine as the UI (core.file_sorter_core).
#
# Safety rules (nobody is at the screen to confirm anything):
#   * delete rules only run if the rule has "Auto-delete" ticked; otherwise
#     the delete is skipped.
#   * files are only acted on once they look finished (core/file_safety.py:
#     not empty, quiet for `settle_seconds`, no editor lock file, not open for
#     writing by another program). A file that isn't ready is skipped this pass
#     and looked at again next poll - it never blocks the other files.
#   * a file already handled (unchanged since) is not handled again, so a
#     "copy" rule can't copy the same file every poll.
#   * files already inside a rule's destination folder are ignored, so a
#     "move into a subfolder of the watched folder" rule can't loop.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import json
import time
import datetime

import app_data
from core.jsonio import write_json_atomic
import core.file_sorter_core as fsc
import core.file_safety as safety

CONFIG_NAME = "_watch_config.json"
STATE_NAME = "_watch_state.json"
LOG_NAME = "_watch.log"
POLL_SECONDS = 20
PRUNE_AT = 5000          # above this many entries, forget files that no longer exist
MAX_RETRY_DELAY = 3600
MAX_LOG_BYTES = 200_000


def _p(name):
    return os.path.join(fsc._rulesets_dir(), name)


def load_config():
    try:
        with open(_p(CONFIG_NAME), encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    return {"enabled": bool(cfg.get("enabled", False)),
            "source_folder": cfg.get("source_folder", ""),
            "recursive": bool(cfg.get("recursive", True)),
            "ruleset": cfg.get("ruleset", fsc.LAST_USED_KEY),
            "settle_seconds": _settle(cfg.get("settle_seconds"))}


def commit_profile(rules, source_folder, recursive, settle_seconds):
    """'Watch this folder with these rules': save a separate profile the service runs.
    Editing the File Sorter screen afterwards never changes it (F-04)."""
    if not fsc.save_ruleset(fsc.WATCH_PROFILE_KEY, rules):
        return False
    return save_config({"enabled": True, "source_folder": source_folder,
                        "recursive": bool(recursive), "ruleset": fsc.WATCH_PROFILE_KEY,
                        "settle_seconds": _settle(settle_seconds)})


def set_enabled(on):
    """Switch watching on or off without touching the folder, rules or settle time."""
    cfg = load_config()
    cfg["enabled"] = bool(on)
    return save_config(cfg)


def _settle(value):
    """Seconds a file must stay unchanged; falls back to the default."""
    try:
        return max(0.0, min(3600.0, float(value)))
    except (TypeError, ValueError):
        return fsc.SETTLE_SECONDS


def save_config(cfg):
    try:
        write_json_atomic(_p(CONFIG_NAME), cfg)
        return True
    except Exception as e:
        print(f"FileSorter watch: save config failed: {e}")
        return False


def _load_state():
    try:
        with open(_p(STATE_NAME), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        try:                                  # unreadable: keep it for inspection, start clean
            os.replace(_p(STATE_NAME), _p(STATE_NAME) + ".bad")
        except OSError:
            pass
        return {}


def _save_state(state):
    """Written atomically, and never trimmed while the files still exist: forgetting a
    file that is still there made the watcher handle it again (copies every poll)."""
    if len(state) > PRUNE_AT:
        for k in [k for k in state if not os.path.exists(k)]:
            state.pop(k, None)
    try:
        write_json_atomic(_p(STATE_NAME), state)
    except Exception:
        pass


def _log_line(msg):
    path = _p(LOG_NAME)
    try:
        if os.path.exists(path) and os.path.getsize(path) > MAX_LOG_BYTES:
            os.replace(path, path + ".old")
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{stamp}  {msg}\n")
    except Exception:
        pass


_failures = {}       # path -> (failed attempts, don't retry before this time)


def _retry_due(path, now):
    f = _failures.get(path)
    return f is None or now >= f[1]


def _note_failure(path, now):
    n = _failures.get(path, (0, 0))[0] + 1
    _failures[path] = (n, now + min(MAX_RETRY_DELAY, POLL_SECONDS * 2 ** n))


_waiting = {}        # path -> last "not ready" reason logged (so it is logged once)


def _sig(path):
    st = os.stat(path)
    return [int(st.st_mtime), st.st_size]


def _dest_dirs(rules):
    out = []
    for r in rules:
        a = r.get("action", {})
        if a.get("type") in ("move", "copy") and a.get("dest"):
            out.append(os.path.normpath(a["dest"]))
    return out


def _inside(path, dirs):
    p = os.path.normpath(path)
    return any(p == d or p.startswith(d + os.sep) for d in dirs)


def _collect(folder, recursive):
    files = []
    if recursive:
        for root_dir, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            files += [os.path.join(root_dir, n) for n in names
                      if not n.startswith(".")]
    else:
        for n in os.listdir(folder):
            p = os.path.join(folder, n)
            if os.path.isfile(p) and not n.startswith("."):
                files.append(p)
    return files


def scan_once(cfg=None, stop_check=None):
    """One pass. Returns the number of files acted on."""
    cfg = cfg or load_config()
    folder = cfg["source_folder"]
    if not cfg["enabled"] or not folder or not os.path.isdir(folder):
        return 0
    rules = fsc.load_ruleset(cfg["ruleset"])
    if not rules:
        return 0

    state = _load_state()
    skip_dirs = _dest_dirs(rules)
    candidates = []
    for p in _collect(folder, cfg["recursive"]):
        if _inside(p, skip_dirs):
            continue
        try:
            if state.get(p) == _sig(p):
                continue
        except OSError:
            continue
        if not _retry_due(p, time.time()):
            continue
        candidates.append(p)
    if not candidates:
        return 0

    fsc.clear_meta_cache()
    plan = fsc.build_plan(candidates, rules, folder)
    settle = cfg["settle_seconds"]
    acted = 0
    counter = 1
    for path, matched in plan:
        if stop_check and stop_check():
            break
        ready = safety.check(path, settle)
        if not ready.ready:
            # not finished (or in use): leave it, try again next poll
            if _waiting.get(path) != ready.reason:
                _waiting[path] = ready.reason
                _log_line(f"{path}\n  waiting: {ready.reason}")
            continue
        extra = [f[0] for f in fsc.sidecars(path)] if fsc.wants_sidecars(matched) else []
        if not all(safety.is_ready(s, settle) for s in extra):
            continue                  # its .txt is still being written: next poll
        _waiting.pop(path, None)
        _log_line(path)
        current, exists = path, True
        errs = []
        for rule in matched:
            if not exists:
                break
            if current != path and not safety.is_ready(current, settle):
                _log_line("  stopped: the file is no longer ready")
                break
            current, exists = fsc.apply_action(
                current, rule["action"], counter, _log_line,
                confirm_delete=lambda p: False, errors=errs,   # no one to ask
                root=fsc.keep_root(rule, current, folder))
        counter += 1
        acted += 1
        if errs:
            # an action failed (drive missing, disk full...): do not mark the file done,
            # try again later with a growing pause
            _note_failure(path, time.time())
            continue
        _failures.pop(path, None)
        if exists:
            try:
                state[current] = _sig(current)
            except OSError:
                pass
        # the original path is "done" too (e.g. after a copy or a skipped
        # delete it still exists in place)
        for p in [path] + extra:
            if os.path.exists(p):
                try:
                    state[p] = _sig(p)
                except OSError:
                    pass
    if len(_waiting) > 1000:          # forget files that came and went
        _waiting.clear()
    _save_state(state)
    return acted
