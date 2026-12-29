# core/helpers_core.py - programs Srboli can fetch for you: ffmpeg and yt-dlp.
#
# They go into Srboli's own "tools" folder, which is put at the END of PATH, so a copy the
# computer already has always wins. Every download is checked against the SHA-256 its
# publisher lists; without one nothing is installed.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import json
import os
import platform
import shutil
import sys
import tarfile
import threading
import urllib.request
import zipfile

from core.fetch import fetch, FetchError

HELPERS = ("ffmpeg", "yt-dlp")
ABOUT = {
    "ffmpeg": "converts video and sound: HD downloads, mp3, the converter, thumbnails",
    "yt-dlp": "gets videos from links (the Video Downloader)",
}
API = "https://api.github.com/repos/"
# (system, machine) -> (release of which project, how its file name ends, about MB)
FFMPEG = {
    ("Windows", "AMD64"): ("GyanD/codexffmpeg/releases/latest", "essentials_build.zip", 120),
    ("Windows", "ARM64"): ("BtbN/FFmpeg-Builds/releases/tags/latest",
                           "ffmpeg-master-latest-winarm64-gpl.zip", 150),
    ("Linux", "x86_64"): ("BtbN/FFmpeg-Builds/releases/tags/latest",
                          "ffmpeg-master-latest-linux64-gpl.tar.xz", 65),
    ("Linux", "aarch64"): ("BtbN/FFmpeg-Builds/releases/tags/latest",
                           "ffmpeg-master-latest-linuxarm64-gpl.tar.xz", 55),
}
_busy = {}                  # name -> what it is doing, shown by the settings block
_lock = threading.Lock()


def tools_dir():
    import app_data
    return os.path.join(app_data.get_data_dir(), "tools")


def add_to_path():
    folder = tools_dir()
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if folder not in parts:
        os.environ["PATH"] = os.pathsep.join(parts + [folder])


def supported():
    return "ANDROID_ARGUMENT" not in os.environ


def _exe(name):
    return name + ".exe" if os.name == "nt" else name


def _ffmpeg_entry():
    return FFMPEG.get((platform.system(), platform.machine())) if supported() else None


def status(name):
    """{"name", "found": path or "", "ours": bool, "can": bool, "mb": int, "note": str}"""
    own = os.path.join(tools_dir(), _exe(name))
    if name == "yt-dlp":
        from core import video_dl_core as v
        how, where = v.backend()
        found = where if how == "program" else ("built in" if how else "")
        can, mb = bool(v.asset_for()), 20
        ours = where == v.own_program()
    else:
        found = shutil.which("ffmpeg") or (own if os.path.isfile(own) else "")
        entry = _ffmpeg_entry()
        can, mb = bool(entry), entry[2] if entry else 0
        ours = bool(found) and os.path.abspath(found) == os.path.abspath(own)
    note = _busy.get(name, "")
    if not found and not can:
        note = ("install it with: brew install ffmpeg" if sys.platform == "darwin"
                else "no ready download for this device")
    return {"name": name, "found": found, "ours": ours, "can": can, "mb": mb, "note": note}


def release_asset(where, ending, opener=urllib.request.urlopen):
    """(address, sha256) of the newest release's file whose name ends like `ending`."""
    request = urllib.request.Request(API + where, headers={"Accept": "application/vnd.github+json",
                                                           "User-Agent": "Srboli"})
    with opener(request, timeout=30) as reply:
        data = json.loads(reply.read())
    for asset in data.get("assets") or []:
        if asset.get("name", "").endswith(ending):
            kind, _, digest = str(asset.get("digest") or "").partition(":")
            if kind != "sha256" or not digest:
                raise FetchError("The release has no checksum, so it was not installed.")
            return asset["browser_download_url"], digest
    raise FetchError("The release does not have the file for this computer.")


def take_programs(archive, folder, names, extra=()):
    """Only the files called `names` out of a zip or tar, written straight into `folder`.
    The `extra` ones are taken when the download has them."""
    os.makedirs(folder, exist_ok=True)
    wanted = {_exe(n) for n in names}
    also = {_exe(n) for n in extra}
    got = set()

    def put(name, source):
        target = os.path.join(folder, name)
        with open(target + ".part", "wb") as out:
            shutil.copyfileobj(source, out)
        os.chmod(target + ".part", 0o755)
        os.replace(target + ".part", target)
        got.add(name)

    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                name = info.filename.rsplit("/", 1)[-1]
                if name in wanted | also and not info.is_dir():
                    with z.open(info) as source:
                        put(name, source)
    else:
        with tarfile.open(archive) as tar:
            for member in tar:
                name = member.name.rsplit("/", 1)[-1]
                if name in wanted | also and member.isfile():
                    with tar.extractfile(member) as source:
                        put(name, source)
    if not wanted <= got:
        raise FetchError("The download does not contain " + ", ".join(sorted(wanted - got)) + ".")


def _install_ffmpeg(progress, cancelled):
    entry = _ffmpeg_entry()
    if not entry:
        raise FetchError("There is no ffmpeg download for this device.")
    url, digest = release_asset(entry[0], entry[1])
    folder = tools_dir()
    os.makedirs(folder, exist_ok=True)
    part = os.path.join(folder, "ffmpeg.download")
    try:
        fetch(url, part, digest, progress, cancelled)
        take_programs(part, folder, ("ffmpeg", "ffprobe"), extra=("ffplay",))
    finally:
        if os.path.exists(part):
            os.remove(part)


def install(name, progress=None, cancelled=lambda: False):
    """Download (or update) one helper. RuntimeError with words for the user."""
    with _lock:
        if _busy.get(name, "").startswith("downloading"):
            raise RuntimeError(f"{name} is already being downloaded.")
        _busy[name] = "downloading..."

    def step(done, total):
        _busy[name] = (f"downloading {done * 100 // total}%" if total
                       else f"downloading {done // 1_000_000} MB")
        if progress:
            progress(done, total)

    try:
        if name == "yt-dlp":
            from core import video_dl_core as v
            v.install_program(step, cancelled)
        else:
            _install_ffmpeg(step, cancelled)
        _busy[name] = ""
    except (OSError, ValueError, FetchError, RuntimeError, tarfile.TarError, zipfile.BadZipFile) as e:
        _busy[name] = f"failed: {e}"
        raise RuntimeError(f"Couldn't get {name}: {e}")


def remove(name):
    """Delete Srboli's own copy. A copy the computer has is never touched."""
    files = ("ffmpeg", "ffprobe", "ffplay") if name == "ffmpeg" else (name,)
    for n in files:
        path = os.path.join(tools_dir(), _exe(n))
        if os.path.isfile(path):
            os.remove(path)
    _busy[name] = ""


def missing():
    return [s["name"] for s in map(status, HELPERS) if not s["found"] and s["can"]]


def download_missing(done=lambda name, error: None):
    """In the background, one after another. Returns the thread, or None with nothing to do."""
    if not supported() or os.environ.get("SRBOLI_NO_DOWNLOADS"):
        return None
    wanted = missing()
    if not wanted:
        return None

    def run():
        for name in wanted:
            try:
                install(name)
                done(name, "")
            except Exception as e:                  # no network at start-up is normal
                done(name, str(e))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread
