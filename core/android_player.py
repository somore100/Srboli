# core/android_player.py - the Music Player's playback on Android. Desktop uses pygame;
# the APK has no pygame, so on the phone the playlist is handed to
# java/org/somore100/srboli/PlayerService.java (a foreground service with a MediaSession
# and a media notification: previous / play-pause / next / stop, lock-screen controls).
# The service owns the queue, so the next track starts even while Srboli is in the
# background. Python only sends commands and reads the state back.
#
# Every call is wrapped: off Android, or if anything Java-side fails, the methods are
# quiet no-ops and state() returns None, so playback problems never crash the app.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ
REPEATS = ("all", "one", "off")


def to_percent(volume):
    """0.0-1.0 slider value -> whole percent 0-100 for the service."""
    try:
        return int(round(max(0.0, min(1.0, float(volume))) * 100))
    except (TypeError, ValueError):
        return 80


def read_state(svc):
    """The service's static fields -> {index, playing, paused, ended, pos, dur, error},
    or None when nothing is loaded. `svc` is the PlayerService class (or a fake)."""
    mp = svc.player
    if mp is None:
        return {"index": int(svc.queueIndex), "playing": False, "paused": False,
                "ended": bool(svc.ended), "pos": 0.0, "dur": 0.0,
                "error": str(svc.lastError or "")}
    try:
        pos = mp.getCurrentPosition() / 1000.0
        dur = mp.getDuration() / 1000.0
    except Exception:
        pos = dur = 0.0
    return {"index": int(svc.queueIndex), "playing": True, "paused": bool(svc.paused),
            "ended": False, "pos": max(0.0, pos), "dur": max(0.0, dur),
            "error": str(svc.lastError or "")}


class AndroidPlayer:
    def __init__(self, android=None, svc=None, ctx=None):
        self.android = ON_ANDROID if android is None else android
        self._svc, self._ctx = svc, ctx
        self._asked = False

    @property
    def available(self):
        return self.android and self._load()

    def _load(self):
        if self._svc is not None:
            return True
        try:
            from jnius import autoclass
            self._svc = autoclass("org.somore100.srboli.PlayerService")
            self._ctx = autoclass("org.kivy.android.PythonActivity").mActivity
            return True
        except Exception as e:
            print(f"Srboli: Android player unavailable: {e}")
            return False

    def _call(self, fn):
        if not self.available:
            return False
        try:
            fn(self._svc)
            return True
        except Exception as e:
            print(f"Srboli: Android player call failed: {e}")
            return False

    def _ask_notifications(self):
        """Android 13+: the media notification needs the permission. Android shows
        its own popup only if it is not granted yet; ask once per run."""
        if self._asked:
            return
        self._asked = True
        try:
            from core.android_storage import request_notification_permission
            request_notification_permission()
        except Exception:
            pass

    def play(self, paths, index, repeat="all", volume=0.8):
        self._ask_notifications()
        repeat = repeat if repeat in REPEATS else "all"
        return self._call(lambda s: s.playQueue(self._ctx, list(paths), int(index),
                                                repeat, float(volume)))

    def _send(self, name, value=0):
        return self._call(lambda s: s.send(self._ctx, getattr(s, name), int(value)))

    def toggle(self):
        return self._send("ACTION_TOGGLE")

    def next(self):
        return self._send("ACTION_NEXT")

    def prev(self):
        return self._send("ACTION_PREV")

    def stop(self):
        return self._send("ACTION_STOP")

    def seek(self, seconds):
        return self._send("ACTION_SEEK", max(0, int(seconds * 1000)))

    def set_volume(self, volume):
        return self._send("ACTION_VOLUME", to_percent(volume))

    def set_speed(self, speed):
        return self._send("ACTION_SPEED", int(round(speed * 100)))

    def set_repeat(self, repeat):
        return self._call(lambda s: s.setRepeat(repeat if repeat in REPEATS else "all"))

    def state(self):
        if not self.available:
            return None
        try:
            return read_state(self._svc)
        except Exception:
            return None
