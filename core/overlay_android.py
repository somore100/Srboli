# core/overlay_android.py - the app's side of the floating button
# (java/org/somore100/srboli/FloatingButton.java).
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os


def supported():
    return "ANDROID_ARGUMENT" in os.environ


def _button():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.FloatingButton")


def _activity():
    from jnius import autoclass
    return autoclass("org.kivy.android.PythonActivity").mActivity


def is_on():
    """True once the user has allowed "Display over other apps"."""
    return bool(supported() and _button().allowed(_activity()))


def is_shown():
    return bool(supported() and _button().shown())


def show():
    _button().show(_activity())


def hide():
    _button().hide()


def _open(action):
    from jnius import autoclass
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    activity = _activity()
    intent = Intent(action)
    intent.setData(Uri.parse("package:" + activity.getPackageName()))
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    activity.startActivity(intent)


def open_overlay_settings():
    _open("android.settings.action.MANAGE_OVERLAY_PERMISSION")


def open_app_info():
    """Where "Allow restricted settings" hides, under the three dots."""
    _open("android.settings.APPLICATION_DETAILS_SETTINGS")


# ── how the SRB button looks ─────────────────────────────────────────────────
SIZE_NAMES = ["tiny", "small", "medium", "large"]


def look():
    """(index into SIZE_NAMES, True when it shows the app logo instead of "SRB")."""
    if not supported():
        return 1, False
    size, _, logo = str(_button().getLook(_activity())).partition("|")
    return int(size), logo == "1"


def set_look(size, logo):
    if supported():
        _button().setLook(_activity(), int(size), bool(logo))


# ── the buttons in the ring ──────────────────────────────────────────────────
# Stored on the Java side, one per line: "srboli", "calc", "music", "record", "replay"
# or "app|package|label".
DEFAULT_ITEMS = ["srboli", "calc", "music", "record"]
MAX_ITEMS = 6
BUILT_IN = {"srboli": "Open Srboli", "calc": "Calculator", "music": "Music panel",
            "record": "Screen recording", "replay": "Replay (clip the last moments)"}


def parse_items(text):
    """[(kind, package, label, own)] from the stored text; junk lines are dropped.
    own: True when the item has a bubble of its own (a "+" in front of its line)
    instead of a place in the ring."""
    out = []
    for line in (text or "").split("\n"):
        line = line.strip()
        own = line.startswith("+")
        parts = line.lstrip("+").split("|", 2)
        if parts[0] in BUILT_IN and len(parts) == 1:
            out.append((parts[0], "", BUILT_IN[parts[0]], own))
        elif parts[0] == "app" and len(parts) == 3 and parts[1] and parts[2]:
            out.append(("app", parts[1], parts[2], own))
    seen, unique = set(), []
    for it in out:
        if it[:2] not in seen:
            seen.add(it[:2])
            unique.append(it)
    return unique[:MAX_ITEMS]


def encode_items(items):
    return "\n".join(("+" if own else "") + (k if k != "app" else f"app|{pkg}|{label}")
                     for k, pkg, label, own in items)


def items():
    if not supported():
        return parse_items(encode_items([(k, "", "", False) for k in DEFAULT_ITEMS]))
    return parse_items(str(_button().getItems(_activity())))


def set_items(new):
    if supported():
        _button().setItems(_activity(), encode_items(parse_items(encode_items(new))))


def installed_apps():
    """[(package, label)] of apps with a launcher icon, by name."""
    if not supported():
        return []
    out = []
    for line in _button().installedApps(_activity()):
        pkg, _, label = str(line).partition("|")
        out.append((pkg, label))
    return out


# ── screen recording (java/.../ScreenRecordService.java) ─────────────────────
def _recorder():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.ScreenRecordService")


def is_recording():
    return bool(supported() and _recorder().recording())


def toggle_recording():
    if supported():
        _button().toggleRecording(_activity())


# ── replay: the last moments are kept ready, and saved only when asked ───────
REPLAY_LENGTHS = (30, 60, 120, 300)


def length_text(seconds):
    return f"{seconds} s" if seconds < 60 else f"{seconds // 60} min"


def is_replaying():
    return bool(supported() and _recorder().replaying())


def toggle_replay():
    if supported():
        _button().toggleReplay(_activity())


def save_replay(seconds):
    if supported():
        _recorder().save(_activity(), int(seconds))


def replay_seconds():
    return int(_button().replaySeconds(_activity())) if supported() else 60


def next_replay_seconds():
    longer = [s for s in REPLAY_LENGTHS if s > replay_seconds()]
    if supported():
        _button().setReplaySeconds(_activity(), longer[0] if longer else REPLAY_LENGTHS[0])


def sound_name():
    """What recordings hear: "device", "device + mic", "microphone" or "off"."""
    return str(_button().soundName(_activity())) if supported() else "device"


def next_record_sound():
    if supported():
        _button().nextRecordSound(_activity())


def hidden_in_recording():
    """True when the floating button is kept out of the recorded picture."""
    return bool(supported() and _button().hiddenInRecording(_activity()))


def set_hidden_in_recording(on):
    if supported():
        _button().setHiddenInRecording(_activity(), bool(on))


def last_recording():
    """Where the last recording was saved, or ""."""
    return str(_recorder().last()) if supported() else ""
