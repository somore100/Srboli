# core/media_notify_core.py - what the Android media notification of the Music Player
# shows, and what its buttons do. Pure Python (the Android part is core/android_media.py).
#
#   snapshot(...)          the player's state as notification fields
#   needs_update(old, new, elapsed)   only post again when something real changed
#   command(action, snap)  which player method a button press (or lock-screen
#                          control) should call: ("method", args) or None

STOPPED, PLAYING, PAUSED = "stopped", "playing", "paused"
DRIFT = 2.0          # seconds the reported position may drift before we re-post


def snapshot(title, playing, paused, position, duration):
    state = STOPPED if not playing else (PAUSED if paused else PLAYING)
    return {"title": title or "Srboli Music", "state": state,
            "pos_ms": max(0, int((position or 0) * 1000)),
            "dur_ms": max(0, int((duration or 0) * 1000))}


def needs_update(old, new, elapsed=0.0):
    """True when the notification should be posted again. Android moves the progress
    bar by itself while playing, so a normal tick does not need a re-post; a new
    track, play/pause, a new duration or a seek (position jumped) does."""
    if old is None:
        return new["state"] != STOPPED
    if any(old[k] != new[k] for k in ("title", "state", "dur_ms")):
        return True
    if new["state"] != PLAYING:
        return False
    expected = old["pos_ms"] + int(elapsed * 1000)
    return abs(new["pos_ms"] - expected) > DRIFT * 1000


def command(action, snap):
    """('method_name', args) for the music screen, or None (nothing to do)."""
    state = (snap or {}).get("state", STOPPED)
    action = (action or "").strip().lower()
    if action == "play":
        if state == PAUSED:
            return ("_toggle_pause", ())
        if state == STOPPED:
            return ("_play_current", ())
        return None
    if action == "pause":
        return ("_toggle_pause", ()) if state == PLAYING else None
    if action in ("playpause", "toggle"):
        return command("pause" if state == PLAYING else "play", snap)
    if action == "next":
        return ("_next_track", ())
    if action in ("prev", "previous"):
        return ("_prev_track", ())
    if action == "stop":
        return ("_stop", ()) if state != STOPPED else None
    if action.startswith("seek:"):
        try:
            return ("_seek_to", (max(0, int(action[5:])) / 1000.0,))
        except ValueError:
            return None
    return None
