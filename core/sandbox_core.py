# core/sandbox_core.py - run someone else's program so that it sees only what it is
# given (Kivy-free). Linux, with bubblewrap; elsewhere there is no sandbox and
# available() says why.
#
# Inside: the system read-only, an empty home folder and /tmp, none of your
# environment variables, no network unless allowed, and the paths handed to wrap().
# With the network allowed it can also reach programs listening on this computer.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os
import shutil
import subprocess
import sys

_KEEP = ("LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ", "COLUMNS", "NO_COLOR",
         "PYTHONUNBUFFERED", "PYTHONIOENCODING")
_checked = None


def available():
    """'' when programs can be sandboxed here, else why not."""
    global _checked
    if _checked is None:
        _checked = _why_not()
    return _checked


def _why_not():
    if not sys.platform.startswith("linux") or "ANDROID_ARGUMENT" in os.environ:
        return "There is no sandbox on this kind of computer yet."
    if not shutil.which("bwrap"):
        return "Install the \"bubblewrap\" package to sandbox add-ons."
    try:            # some systems do not let an ordinary user make one
        done = subprocess.run([shutil.which("bwrap"), "--unshare-all", "--ro-bind", "/", "/",
                               "true"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return "This system does not let Srboli make a sandbox."
    return "" if done.returncode == 0 else "This system does not let Srboli make a sandbox."


def _within(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def home():
    return os.path.realpath(os.path.expanduser("~"))


def too_wide(path, private=()):
    """Would handing this over give away the home folder, or Srboli's own data?"""
    real = os.path.realpath(path)
    if _within(home(), real):                       # home itself, or anything above it
        return True
    return any(_within(os.path.realpath(p), real) or _within(real, os.path.realpath(p))
               for p in private)


def _interpreter(path):
    """The program named on a script's first line ('' when it is not a script)."""
    try:
        with open(path, "rb") as f:
            first = f.readline(512)
    except OSError:
        return ""
    words = first[2:].decode("utf-8", errors="replace").split() if first[:2] == b"#!" else []
    return words[0] if words and os.path.isabs(words[0]) else ""


def _program(path, script=True):
    """What has to be visible for this program to start."""
    out = []
    interpreter = _interpreter(path) if script else ""
    if interpreter:
        out += _program(interpreter, False)
    user = os.path.join(home(), ".local")
    for p in (os.path.abspath(path), os.path.realpath(path)):
        if _within(p, "/usr") or not os.path.exists(p):
            continue
        folder = os.path.dirname(p)
        prefix = os.path.dirname(folder)
        whole = os.path.basename(folder) == "bin" and any(
            os.path.exists(os.path.join(prefix, m)) for m in ("pyvenv.cfg", "lib/node_modules"))
        if whole and not too_wide(prefix) and prefix != user:
            out.append(prefix)
        elif _within(p, user) and folder == os.path.join(user, "bin"):
            out += [p, os.path.join(user, "lib")]   # pip install --user
        elif too_wide(folder):
            out.append(p)
        else:
            out.append(folder)
    return out


def arguments(argv, cwd, private=()):
    """The files and folders named on the command line, which the program may read."""
    out = []
    for word in argv[1:]:
        for part in (word, word.partition("=")[2]):
            path = os.path.join(cwd or os.getcwd(), os.path.expanduser(part)) if part else ""
            if path and os.path.exists(path) and not too_wide(path, private):
                out.append(os.path.abspath(path))
    return out


def wrap(argv, cwd, read=(), write=(), network=False, env=None, building=False):
    """The command that runs argv sandboxed. `building`: an installer, which may
    keep caches in its home; a program being run may not write there."""
    env = os.environ if env is None else env
    me = home()
    out = [shutil.which("bwrap") or "bwrap", "--die-with-parent", "--new-session", "--unshare-all"]
    if network:
        out.append("--share-net")
    out += ["--clearenv", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--ro-bind", "/usr", "/usr"]
    for d in ("/bin", "/sbin", "/lib", "/lib32", "/lib64"):
        if os.path.islink(d):
            out += ["--symlink", os.readlink(d), d]
        elif os.path.isdir(d):
            out += ["--ro-bind", d, d]
    for d in ("/etc", "/opt", "/run/systemd/resolve"):
        out += ["--ro-bind-try", d, d]
    out += ["--tmpfs", me]
    for d in (".cache", ".config", ".local"):
        out += ["--tmpfs", os.path.join(me, d)]
    kept = {k: env[k] for k in _KEEP if k in env}
    kept.update(HOME=me, PATH="/usr/local/bin:/usr/bin:/bin", TMPDIR="/tmp",
                XDG_CACHE_HOME="/tmp/cache", PIP_CACHE_DIR="/tmp/pip",
                npm_config_cache="/tmp/npm")
    for k, v in kept.items():
        out += ["--setenv", k, v]
    for path in dict.fromkeys(_program(argv[0]) + [os.path.abspath(p) for p in read]):
        out += ["--ro-bind-try", path, path]
    for path in dict.fromkeys(os.path.abspath(p) for p in write):
        out += ["--bind", path, path]
    if not building:
        out += ["--remount-ro", me]     # a save to a place it was not given fails, loudly
    if cwd:
        out += ["--chdir", os.path.abspath(cwd)]
    return out + ["--"] + list(argv)
