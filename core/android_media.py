# core/android_media.py - the Android media notification of the Music Player (shade and
# lock-screen controls). Talks to java/org/somore100/srboli/MediaBridge.java through
# pyjnius. Everything here is a quiet no-op off Android, and any Android failure is
# swallowed: the music must keep playing even if the notification cannot be shown.
import os

from core import media_notify_core as mn

_ON_ANDROID = "ANDROID_ARGUMENT" in os.environ

try:
    if not _ON_ANDROID:
        raise ImportError
    from jnius import PythonJavaClass, autoclass, java_method

    class _Listener(PythonJavaClass):
        __javainterfaces__ = ["org/somore100/srboli/MediaBridge$Listener"]
        __javacontext__ = "app"

        def __init__(self, callback):
            super().__init__()
            self.callback = callback

        @java_method("(Ljava/lang/String;)V")
        def onAction(self, action):
            try:
                self.callback(str(action))
            except Exception as e:
                print(f"Srboli media action failed: {e}")
except Exception:
    _Listener = None


class MediaControls:
    """on_action(action) is called (from Android's UI thread) for button presses."""

    def __init__(self, on_action, android=None):
        self.on_action = on_action
        self.android = _ON_ANDROID if android is None else android
        self._bridge = None
        self._listener = None
        self._ok = None
        self.last = None              # the last snapshot posted

    def _start(self):
        if self._ok is not None:
            return self._ok
        self._ok = False
        if not self.android or _Listener is None:
            return False
        try:
            self._bridge = autoclass("org.somore100.srboli.MediaBridge")
            ctx = autoclass("org.kivy.android.PythonActivity").mActivity
            self._listener = _Listener(self.on_action)     # keep a reference
            self._bridge.start(ctx, self._listener)
            self._ok = True
        except Exception as e:
            print(f"Srboli media notification unavailable: {e}")
        return self._ok

    def show(self, snap, elapsed=0.0):
        """Post (or refresh) the notification for this snapshot when it changed."""
        if not mn.needs_update(self.last, snap, elapsed):
            if snap["state"] == mn.STOPPED and self.last is not None:
                self.clear()
            return False
        if snap["state"] == mn.STOPPED:
            self.clear()
            return False
        self.last = dict(snap)
        if not self._start():
            return False
        try:
            self._bridge.update(snap["title"], snap["state"] == mn.PLAYING,
                                snap["pos_ms"], snap["dur_ms"])
            return True
        except Exception as e:
            print(f"Srboli media notification update failed: {e}")
            return False

    def clear(self):
        self.last = None
        if self._ok and self._bridge is not None:
            try:
                self._bridge.stop()
            except Exception:
                pass
            self._ok = None              # start() again next time
