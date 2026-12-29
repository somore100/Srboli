# core/autostart.py — "start the background service at login" toggle.
#
# Kivy-free. Two mechanisms, chosen by platform:
#   Linux:   an XDG autostart .desktop file in ~/.config/autostart
#   Windows: a value under HKCU\...\CurrentVersion\Run
# macOS isn't wired up yet (a LaunchAgent plist would be the equivalent)
# — matches the project's general "macOS is an open gap" scope. is_enabled()
# and disable() are harmless no-ops there; enable() reports it plainly
# rather than silently doing nothing.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause

import os
import shlex
import platform

_DESKTOP_NAME = "srboli-daemon.desktop"
_RUN_VALUE_NAME = "SrboliDaemon"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APPROVED_RUN = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def _platform():
    # python-for-android reports platform.system() == "Linux", which sent
    # the Android app into the Linux ~/.config/autostart code (and
    # "[Errno 13] Permission denied: /data/.config"). Android has no such
    # mechanism, so name it explicitly and report it as unsupported.
    if "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ:
        return "Android"
    return platform.system()


def _desktop_path():
    return os.path.join(os.path.expanduser("~"), ".config", "autostart",
                        _DESKTOP_NAME)


def _cmd_str(cmd):
    if _platform() == "Windows":
        import subprocess
        return subprocess.list2cmdline(list(cmd))        # Windows reads "double quotes"
    return " ".join(shlex.quote(c) for c in cmd)


def _win_approved():
    """False when the Startup Manager switched our entry off (StartupApproved flag)."""
    try:
        import winreg
        from core.startup_core import approved_flag
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _APPROVED_RUN) as k:
            data, _t = winreg.QueryValueEx(k, _RUN_VALUE_NAME)
        return approved_flag(data) if isinstance(data, (bytes, bytearray)) else True
    except Exception:
        return True                 # no flag set means enabled


def _win_clear_disabled():
    """Mark our entry 'enabled' in StartupApproved, so Settings' tick really turns it on."""
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _APPROVED_RUN, 0,
                                winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, _RUN_VALUE_NAME, 0, winreg.REG_BINARY, bytes([2]) + bytes(11))
    except Exception:
        pass


def is_supported():
    return _platform() in ("Linux", "Windows")


def is_enabled():
    system = _platform()
    if system == "Windows":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                winreg.QueryValueEx(k, _RUN_VALUE_NAME)
        except OSError:
            return False
        return _win_approved()
    if system == "Linux":
        path = _desktop_path()
        if not os.path.isfile(path):
            return False
        try:                         # the Startup Manager disables an entry with Hidden=true
            from core.startup_core import parse_desktop, desktop_disabled
            with open(path, encoding="utf-8", errors="replace") as f:
                return not desktop_disabled(parse_desktop(f.read()))
        except OSError:
            return False
    return False


def enable(cmd):
    """Make `cmd` (an argv list) run at login. Returns (ok, error)."""
    system = _platform()
    if system == "Windows":
        import winreg
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as k:
                winreg.SetValueEx(k, _RUN_VALUE_NAME, 0, winreg.REG_SZ,
                                  _cmd_str(cmd))
            _win_clear_disabled()
            return True, None
        except OSError as e:
            return False, str(e)

    if system == "Linux":
        path = _desktop_path()
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Srboli background service\n"
            f"Exec={_cmd_str(cmd)}\n"
            "Terminal=false\n"
            "Hidden=false\n"
            "NoDisplay=false\n"
            "X-GNOME-Autostart-enabled=true\n"
            "Comment=Reminders and background tasks for Srboli\n"
        )
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp, path)
            return True, None
        except OSError as e:
            return False, str(e)

    return False, f"Autostart isn't supported on {system} yet."


def disable():
    """Undo enable(). Returns (ok, error). Fine to call when already off."""
    system = _platform()
    if system == "Windows":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, _RUN_VALUE_NAME)
        except FileNotFoundError:
            pass
        except OSError as e:
            return False, str(e)
        return True, None

    if system == "Linux":
        try:
            if os.path.isfile(_desktop_path()):
                os.remove(_desktop_path())
        except OSError as e:
            return False, str(e)
        return True, None

    return True, None      # nothing was ever enabled on an unsupported OS
