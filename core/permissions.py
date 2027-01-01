# core/permissions.py - which Android permission a tool needs, and when to ask.
# The app no longer asks for everything at startup: a tool asks the first time
# it is opened, with a one-line reason. Kivy-free, so it is unit-testable.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

# Every tool that browses the phone's shared storage. Without "all files
# access" Android lists folders such as Music as EMPTY (no error), which looked
# like "no files" in the Music Player.
STORAGE_ROUTES = {"gallery", "file_sorter", "fast_transfer", "music",
                  "converter", "file_inspector", "backup", "sync", "video", "explorer", "speech",
                  "compressor", "volumes", "disk_space", "vault", "file_lock", "image_tools",
                  "combine", "picture_text", "sticker", "image_viewer",
                  "media_viewer", "archive",
                  "gif_gallery", "knowledge"}
NOTIFY_ROUTES = {"reminders", "music"}   # music: the media controls notification

REASONS = {
    "storage": ("This tool works on files outside Srboli's own folder, which "
                "Android only allows with the \"all files access\" permission. "
                "Srboli only touches the folders you pick."),
    "notify": ("Reminders show a notification when they are due, and the Music Player "
               "puts its play / pause controls in one. Android needs your permission "
               "for notifications."),
}


def needed(route, on_android, has_storage, has_notify, asked):
    """'storage' / 'notify' when opening `route` should ask, else None.
    `asked` holds the kinds already asked this session (never ask twice)."""
    if not on_android:
        return None
    if route in STORAGE_ROUTES and not has_storage and "storage" not in asked:
        return "storage"
    if route in NOTIFY_ROUTES and not has_notify and "notify" not in asked:
        return "notify"
    return None


# What Settings > Permissions shows. Nothing is required: without a permission
# only the tools that need it ask again (or stay limited).
TOOLS = {
    "storage": "File Explorer, Gallery Sorter, Music, Video Player, Backup, Sync, File Converter, File Inspector, "
               "Fast Transfer, File Rules, Disk Space, Vault, File Lock, Image Tools, Combine, "
               "Picture to Text, Sticker & GIF Maker, Archive Manager",
    "notify": "Reminders, Music (play / pause controls in the notification)",
}
TITLES = {"storage": "Files on the phone (all files access)",
          "notify": "Notifications"}


TOOLS["mic"] = "Speech (dictation)"
TOOLS["floating"] = "Floating button (Overlay Sandbox > Use it for real)"
TITLES["mic"] = "Microphone"
TITLES["floating"] = "Display over other apps"


def rows(has_storage, has_notify, has_mic=None, floating=None):
    """[(kind, title, granted, used_by)] for the Settings block. The microphone and
    floating tools rows are only there when their state is given."""
    out = [("storage", TITLES["storage"], bool(has_storage), TOOLS["storage"]),
           ("notify", TITLES["notify"], bool(has_notify), TOOLS["notify"])]
    if has_mic is not None:
        out.append(("mic", TITLES["mic"], bool(has_mic), TOOLS["mic"]))
    if floating is not None:
        out.append(("floating", TITLES["floating"], bool(floating), TOOLS["floating"]))
    return out


RESTRICTED_HELP = (
    "If Android calls the switch \"restricted\" (apps installed from a file): first try "
    "to switch it on, so Android blocks it once. Then press App info, tap the three dots "
    "at the top right of that page, choose Allow restricted settings, and switch it on "
    "again. The three dots only appear after the first blocked attempt.")

# Windows and macOS: there is no popup to answer, only a settings page to open.
DESKTOP_PAGES = {
    "Windows": [("Microphone", "Speech (dictation)", "ms-settings:privacy-microphone"),
                ("Notifications", "Reminders", "ms-settings:notifications")],
    "Darwin": [("Microphone", "Speech (dictation)",
                "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"),
               ("Notifications", "Reminders",
                "x-apple.systempreferences:com.apple.preference.notifications")],
}


def desktop_pages(system=None):
    import platform
    return DESKTOP_PAGES.get(system or platform.system(), [])


def open_page(uri, system=None):
    import platform
    import subprocess
    system = system or platform.system()
    if system == "Windows":
        import os
        os.startfile(uri)
    elif system == "Darwin":
        subprocess.Popen(["open", uri])
