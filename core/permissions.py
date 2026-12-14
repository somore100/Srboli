# core/permissions.py - which Android permission a tool needs, and when to ask.
# The app no longer asks for everything at startup: a tool asks the first time
# it is opened, with a one-line reason. Kivy-free, so it is unit-testable.

# Every tool that browses the phone's shared storage. Without "all files
# access" Android lists folders such as Music as EMPTY (no error), which looked
# like "no files" in the Music Player.
STORAGE_ROUTES = {"gallery", "file_sorter", "fast_transfer", "music",
                  "converter", "file_inspector", "backup", "sync", "video", "explorer", "speech",
                  "compressor", "volumes"}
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
               "Fast Transfer, File Rules",
    "notify": "Reminders, Music (play / pause controls in the notification)",
}
TITLES = {"storage": "Files on the phone (all files access)",
          "notify": "Notifications"}


def rows(has_storage, has_notify):
    """[(kind, title, granted, used_by)] for the Settings block."""
    return [("storage", TITLES["storage"], bool(has_storage), TOOLS["storage"]),
            ("notify", TITLES["notify"], bool(has_notify), TOOLS["notify"])]
