# core/presets.py - ready-made tool lists for Settings. A preset only hides
# tools; nothing is deleted, and "Everything" shows them all again.

_BASICS = ["text_editor", "basic_tools", "reminders", "loading_timer",
           "explorer", "converter", "qr",
           "volumes"]

PRESETS = [
    ("student", "Student", _BASICS + [
        "learn", "math_steps", "plotter", "binary", "full_editor",
        "text_workbench", "compressor", "speech", "ai_chat", "clipboard",
        "pomodoro", "file_inspector", "drawing", "music", "video", "chess",
        "minesweeper"]),
    ("casual", "Casual", _BASICS + [
        "gallery", "music", "video", "video_dl", "drawing", "image_tools",
        "speech", "cleanup", "chess", "minesweeper", "random_tools",
        "draw_guess"]),
    ("developer", "Developer", _BASICS + [
        "text_workbench", "compressor", "script_builder", "binary", "ai_chat",
        "clipboard", "file_inspector", "volumes", "backup", "sync", "disk_space",
        "system_stats", "quickswitcher", "shortcut"]),
    ("all", "Power user (everything)", None),
]


def hidden_for(key, routes):
    """The routes preset `key` hides, out of all `routes`."""
    shown = next(tools for k, _name, tools in PRESETS if k == key)
    return [] if shown is None else [r for r in routes if r not in shown]
