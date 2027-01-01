# core/updater_core.py - is there a newer Srboli on GitHub, and getting it. No Kivy.
#
# Nothing is installed without the user's press, and nothing is used unless it matches the
# checksum GitHub publishes for it. What can be done depends on how this copy was installed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import time
import urllib.request

from core.fetch import FetchError, fetch

LATEST = "https://api.github.com/repos/somore100/Srboli/releases/latest"
PAGE = "https://github.com/somore100/Srboli/releases/latest"
DAY = 24 * 3600
# how this copy was installed -> the end of the release file that replaces it
SUFFIX = {"apk": ".apk", "appimage": "-x86_64.AppImage", "windows": "-Windows.zip",
          "mac": "-macOS.zip", "deb": "_amd64.deb", "rpm": ".x86_64.rpm"}


class UpdateError(Exception):
    pass


def install_kind(android=False, environ=None, frozen=None, executable=None, system=None,
                 exists=os.path.exists):
    environ = os.environ if environ is None else environ
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    executable = executable or sys.executable
    system = system or sys.platform
    if android:
        return "apk"
    if environ.get("APPIMAGE"):
        return "appimage"
    if not frozen:
        return "source"
    if system.startswith("win"):
        return "windows"
    if system == "darwin":
        return "mac"
    if executable.startswith("/opt/srboli"):
        return "deb" if exists("/etc/debian_version") else "rpm"
    return "source"


def numbers(version):
    try:
        return tuple(int(p) for p in version.strip().lstrip("vV").split("."))
    except ValueError:
        return ()


def newer(found, current):
    a, b = numbers(found), numbers(current)
    return bool(a and b) and a > b


def parse(release, kind):
    """{"version", "notes", "name", "url", "sha256", "size"} from GitHub's answer. "url" is
    "" when the release has no checked file for this kind of install."""
    try:
        out = {"version": release["tag_name"].lstrip("vV"),
               "notes": (release.get("body") or "").strip(),
               "name": "", "url": "", "sha256": "", "size": 0}
        suffix = SUFFIX.get(kind)
        for asset in release.get("assets") or []:
            name = asset.get("name", "")
            algorithm, _, digest = str(asset.get("digest") or "").partition(":")
            if (suffix and name.startswith("Srboli-") and name.endswith(suffix)
                    and os.path.basename(name) == name and algorithm == "sha256" and digest
                    and asset["browser_download_url"].startswith("https://github.com/")):
                out.update(name=name, url=asset["browser_download_url"], sha256=digest,
                           size=int(asset.get("size") or 0))
    except (KeyError, TypeError, AttributeError, ValueError):
        raise UpdateError("GitHub gave an answer Srboli doesn't understand.")
    return out


def latest(kind, opener=urllib.request.urlopen):
    try:
        request = urllib.request.Request(LATEST, headers={"Accept": "application/vnd.github+json",
                                                          "User-Agent": "Srboli"})
        with opener(request, timeout=20) as reply:
            release = json.load(reply)
    except (OSError, ValueError) as e:
        raise UpdateError(f"Couldn't ask GitHub: {e}")
    return parse(release, kind)


def download(found, folder, progress=None, cancelled=lambda: False, fetcher=fetch):
    """The release file, checked, in `folder`. Returns its path."""
    if not found["url"] or not found["sha256"]:
        raise UpdateError("This release has no file for your system yet.")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, found["name"])
    part = path + ".part"
    try:
        fetcher(found["url"], part, found["sha256"], progress, cancelled)
        os.replace(part, path)
    except (FetchError, OSError) as e:
        raise UpdateError(str(e))
    finally:
        if os.path.exists(part):
            os.remove(part)
    return path


def replace_appimage(found, running, progress=None, cancelled=lambda: False, fetcher=fetch):
    """Put the new AppImage where the running one is. The old one stays until the new one
    is complete and checked."""
    folder = os.path.dirname(os.path.abspath(running))
    if not os.access(folder, os.W_OK):
        raise UpdateError(f"Srboli may not write in {folder}.")
    new = download(found, os.path.join(folder, ".srboli-update"), progress, cancelled, fetcher)
    try:
        os.chmod(new, os.stat(new).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        os.replace(new, running)
        os.rmdir(os.path.dirname(new))
    except OSError as e:
        raise UpdateError(f"Could not replace the old file: {e}")
    return running


# ----- Linux packages -----
# how a .deb / .rpm is installed: the first of these programs that the system has
INSTALLERS = {"deb": (("apt-get", "install", "-y"),),
              "rpm": (("dnf", "install", "-y"),
                      ("zypper", "--non-interactive", "install", "--allow-unsigned-rpm"))}


def install_package(kind, path, run=subprocess.run, which=shutil.which):
    """Install a downloaded package. Opening the file is not enough: many desktops show a
    .deb in the archive program. pkexec is the system's own window asking for the
    password. Returns (True, "") or (False, why, with the command to type instead)."""
    path = os.path.abspath(path)
    tool = next((t for t in INSTALLERS[kind] if which(t[0])), None)
    typed = "sudo " + " ".join((tool or INSTALLERS[kind][0])) + " " + shlex.quote(path)
    if tool is None or not which("pkexec"):
        return False, f"Install it from a terminal:\n{typed}"
    try:
        done = run(["pkexec", which(tool[0]), *tool[1:], path], capture_output=True, text=True,
                   errors="replace")
    except OSError as e:
        return False, f"{e}\nFrom a terminal:\n{typed}"
    if done.returncode == 0:
        return True, ""
    if done.returncode in (126, 127):           # pkexec: closed, or not allowed
        why = "Not installed: the password was not given."
    else:
        lines = (done.stderr or "").strip().splitlines()
        why = lines[-1][:160] if lines else "The installer failed."
    return False, f"{why}\nFrom a terminal:\n{typed}"


# ----- the once-a-day look at start-up -----
def due(state, now=None):
    return (now or time.time()) - float(state.get("looked") or 0) >= DAY


def worth_telling(found, current, state):
    return newer(found["version"], current) and state.get("skipped") != found["version"]
