# core/presets.py - ready-made tool lists for Settings. A preset only hides
# tools; nothing is deleted, and "Everything" shows them all again.

_BASICS = ["text_editor", "basic_tools", "reminders", "loading_timer",
           "explorer", "converter", "qr"]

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
    ("all", "Power user (everything)", None),
]


def hidden_for(key, routes):
    """The routes preset `key` hides, out of all `routes`."""
    shown = next(tools for k, _name, tools in PRESETS if k == key)
    return [] if shown is None else [r for r in routes if r not in shown]
