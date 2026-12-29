# core/clean_env.py - run system programs without Srboli's own libraries.
#
# A PyInstaller / AppImage build starts Srboli with LD_LIBRARY_PATH pointing at
# the libraries bundled inside it. Every program Srboli launches (ffmpeg,
# xdg-open, gio...) inherits that, loads the bundled libraries instead of the
# system's own and dies with errors like "version GLIBC_2.42 not found".
# PyInstaller keeps the user's original value in LD_LIBRARY_PATH_ORIG; this
# restores it. install() makes subprocess.Popen use the clean environment
# whenever the caller does not pass its own env.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import subprocess

_LIB_VARS = ("LD_LIBRARY_PATH", "LD_PRELOAD", "DYLD_LIBRARY_PATH")
_APPIMAGE_VARS = ("PYTHONHOME", "PYTHONPATH", "APPDIR", "APPIMAGE",
                  "ARGV0", "OWD", "PYINSTALLER_RESET_ENVIRONMENT")
_installed = False


def clean_env(env=None):
    """A copy of `env` (default os.environ) as the user's shell had it."""
    out = dict(os.environ if env is None else env)
    for var in _LIB_VARS:
        orig = out.pop(var + "_ORIG", None)
        if orig is not None:
            out[var] = orig
        elif out.get(var) is not None and _bundled():
            out.pop(var, None)
    if _bundled():
        for var in _APPIMAGE_VARS:
            out.pop(var, None)
    return out


def _bundled():
    import sys
    return bool(getattr(sys, "frozen", False)) or "APPIMAGE" in os.environ


def own_env():
    """For starting another copy of Srboli itself: a new instance that sets up its own
    bundled libraries. Without that it looked for them on the system (no libbz2 on Fedora)."""
    out = clean_env()
    for var in ("APPIMAGE", "APPDIR", "ARGV0", "OWD"):
        if var in os.environ:
            out[var] = os.environ[var]
    out["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return out


def env_for(args):
    """The environment to start the command `args` with."""
    import sys
    if getattr(sys, "frozen", False):
        program = args if isinstance(args, (str, bytes, os.PathLike)) else next(iter(args), "")
        try:
            if os.path.samefile(program, sys.executable):
                return own_env()
        except (OSError, TypeError, ValueError):
            pass
    return clean_env()


def install():
    """Make subprocess.Popen default to env_for() (once)."""
    global _installed
    if _installed:
        return
    _installed = True
    orig_init = subprocess.Popen.__init__

    def __init__(self, args, *a, **kw):
        if kw.get("env") is None:
            kw["env"] = env_for(args)
        orig_init(self, args, *a, **kw)

    subprocess.Popen.__init__ = __init__
