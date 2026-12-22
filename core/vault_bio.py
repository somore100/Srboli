# core/vault_bio.py - the phone's side of the Vault: unlocking with a fingerprint
# (java/.../VaultBiometric.java), and telling the phone's gallery about files.
# Everything here does nothing on a computer.
import os

from kivy.clock import Clock

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ


def _java():
    from jnius import autoclass
    return autoclass("org.somore100.srboli.VaultBiometric")


def _activity():
    from jnius import autoclass
    return autoclass("org.kivy.android.PythonActivity").mActivity


def supported():
    """A phone that has a fingerprint (or equally strong) reader set up."""
    try:
        return bool(ON_ANDROID and _java().available(_activity()))
    except Exception:
        return False


def enabled(ident):
    try:
        return bool(ON_ANDROID and ident and _java().enabled(_activity(), ident))
    except Exception:
        return False


def disable(ident):
    if ON_ANDROID:
        _java().disable(_activity(), ident)


def enable(ident, master, done):
    """done(True, "") once the finger confirmed, else done(False, why)."""
    try:
        _java().enable(_activity(), ident, bytes(master))
    except Exception as e:
        return done(False, f"Fingerprint unlock is not possible: {e}")
    _wait(lambda state, key: done(state == "ok", "" if state == "ok" else state))


def unlock(ident, done):
    """done(key, "") or done(None, why)."""
    try:
        _java().unlock(_activity(), ident)
    except Exception as e:
        return done(None, f"Use the password: {e}")

    def got(state, key):
        if state == "ok" and key is not None:
            done(bytes(b & 0xFF for b in key), "")
        else:
            done(None, state)
    _wait(got)


def _wait(then):
    """The reader answers on Android's thread: look until it has."""
    def look(dt):
        state = str(_java().state())
        if state == "waiting":
            return True
        then(state, _java().take())
        return False
    Clock.schedule_interval(look, 0.2)


def scan_media(path):
    """Make an exported picture or video show up in the gallery."""
    if ON_ANDROID:
        try:
            from core.android_media import scan_file
            scan_file(path)
        except Exception:
            pass


def forget_media(path):
    scan_media(path)                # scanning a missing file drops it from the gallery
