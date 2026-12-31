# core/presets.py - ready-made tool lists for Settings. A preset only hides
# tools; nothing is deleted, and "Everything" shows them all again.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

_BASICS = ["text_editor", "basic_tools", "reminders", "loading_timer",
           "explorer", "converter", "qr", "notebook", "calendar",
           "volumes"]

PRESETS = [
    ("student", "Student", _BASICS + [
        "learn", "math_steps", "plotter", "binary", "full_editor",
        "text_workbench", "compressor", "speech", "ai_chat", "clipboard",
        "pomodoro", "file_inspector", "drawing", "music", "video", "chess",
        "minesweeper", "last_card", "word_games", "sudoku", "board"]),
    ("casual", "Casual", _BASICS + [
        "gallery", "music", "video", "video_dl", "drawing", "image_tools",
        "speech", "cleanup", "chess", "minesweeper", "random_tools",
        "draw_guess", "last_card", "device_share", "word_games", "sudoku", "board"]),
    ("developer", "Developer", _BASICS + [
        "text_workbench", "compressor", "script_builder", "binary", "ai_chat",
        "clipboard", "file_inspector", "volumes", "backup", "sync", "disk_space",
        "system_stats", "quickswitcher", "shortcut", "device_share"]),
    ("all", "Power user (everything)", None),
]


def hidden_for(key, routes):
    """The routes preset `key` hides, out of all `routes`."""
    shown = next(tools for k, _name, tools in PRESETS if k == key)
    return [] if shown is None else [r for r in routes if r not in shown]


# ── presets the user makes ────────────────────────────────────────────────────
# A saved preset remembers which tools are hidden, their order and which category
# each sits in. It is stored in the settings file under "custom_presets".
MAX_CUSTOM = 12


def clean_name(name):
    return " ".join(str(name or "").split())[:24]


def capture(cfg):
    """The layout in `cfg` as a preset."""
    return {"hidden": list(cfg.get("hidden", [])), "order": list(cfg.get("order", [])),
            "group_overrides": dict(cfg.get("group_overrides", {}))}


def clean_custom(raw, known):
    """Only well-formed presets, with tools that no longer exist dropped."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for name, p in raw.items():
        name = clean_name(name)
        if not name or not isinstance(p, dict) or len(out) >= MAX_CUSTOM:
            continue
        lists = {k: [r for r in p.get(k, []) if isinstance(r, str) and r in known]
                 for k in ("hidden", "order")}
        over = p.get("group_overrides")
        lists["group_overrides"] = {r: g for r, g in over.items()
                                    if r in known and isinstance(g, str)} \
            if isinstance(over, dict) else {}
        out[name] = lists
    return out


def apply_custom(cfg, preset, known):
    """Put a saved layout into `cfg`; tools added since it was saved are shown."""
    order = [r for r in preset["order"] if r in known]
    order += [r for r in cfg.get("order", []) if r not in order and r in known]
    cfg["order"] = order
    cfg["hidden"] = [r for r in preset["hidden"] if r in known]
    cfg["group_overrides"] = dict(preset.get("group_overrides", {}))
    return cfg
