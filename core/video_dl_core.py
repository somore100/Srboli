# core/video_dl_core.py - Video Downloader engine (Kivy-free). Uses yt-dlp, which
# is NOT bundled: the Python module (pip install yt-dlp) or the yt-dlp program on
# PATH. Desktop first; on Android it only works if the module is in the build.
#
# Only for videos you may download: your own uploads, free-licensed or public-domain
# media, or sites whose terms allow it. Many sites (YouTube among them) forbid
# downloading in their terms of service.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import glob
import importlib.util
import json
import os
import time
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
from urllib.parse import parse_qs, urlsplit

TERMS_NOTE = ("Only download videos you have the right to: your own, free-licensed "
              "or public-domain ones, or where the site's terms allow it. Many sites, "
              "YouTube among them, forbid downloading in their terms.")

# label -> (yt-dlp format selector, extra postprocessing: "audio" or "")
from core.fetch import FetchError, fetch

FORMATS = {
    "Best (video + sound)": ("bv*+ba/b", ""),
    "Up to 1080p": ("bv*[height<=1080]+ba/b[height<=1080]/b", ""),
    "Up to 720p": ("bv*[height<=720]+ba/b[height<=720]/b", ""),
    "Up to 480p (small)": ("bv*[height<=480]+ba/b[height<=480]/b", ""),
    # m4a: the site's own sound, not re-made. Asked for by name: a phone has no ffmpeg to
    # convert, and the "best" sound of many sites is a .webm that players don't expect
    "Sound only": ("ba[ext=m4a]/ba[acodec^=mp4a]/ba/b", "audio"),
    "MP3 (sound only)": ("ba/b", "mp3"),        # plays everywhere; needs ffmpeg
}
DEFAULT_FORMAT = "Up to 1080p"
OUT_TEMPLATE = "%(title).120B [%(id)s].%(ext)s"

_URL = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.I)


def clean_url(text):
    """The first http(s) link in pasted text, or ''."""
    for word in (text or "").split():
        word = word.strip("<>\"'()[]")
        if _URL.match(word):
            return word
    return ""


def all_urls(text):
    """Every http(s) link in pasted text, in order, each once."""
    return list(dict.fromkeys(u for u in map(clean_url, (text or "").split()) if u))


LIST_LIMIT = 200            # a list is counted this far; a longer one is "more than"


def surely_one(url):
    """True when the link can only be one video (no need to look first). A video
    that is also in a playlist counts: only the video is downloaded."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host == "youtu.be":
        return len(parts.path) > 1
    if host == "youtube.com" or host.endswith(".youtube.com"):
        if parts.path == "/watch":
            return "v" in parse_qs(parts.query)
        return bool(re.match(r"/(shorts|live|embed)/[^/]+", parts.path))
    return False


def _count(info):
    entries = info.get("entries")
    return 1 if entries is None else sum(_count(e) for e in entries if e is not None)


def list_of(info):
    """(how many, title) when yt-dlp's answer is a list of several videos, else None."""
    if not isinstance(info, dict) or info.get("entries") is None:
        return None
    count = _count(info)
    return (count, str(info.get("title") or "")) if count > 1 else None


def list_info(url, cancel=None):
    """Look at a link without downloading it: (how many, title) for a channel,
    playlist or search page, None for one video or when it can't be told (the
    download then says what is wrong). Blocking: run it in a thread."""
    url = clean_url(url)
    if not url or surely_one(url):
        return None
    kind, where = backend()
    if kind == "module" and not in_process():
        kind, where = "program", [sys.executable, "-m", "yt_dlp"]
    try:
        if kind == "module":
            import yt_dlp
            fix_streams()
            opts = {"extract_flat": "in_playlist", "noplaylist": True, "quiet": True,
                    "no_warnings": True, "playlistend": LIST_LIMIT + 1, "socket_timeout": 20,
                    "extractor_retries": 1, "ignore_no_formats_error": True}
            if js_runtime() == "node":
                opts["js_runtimes"] = {"node": {}}
            with yt_dlp.YoutubeDL(opts) as y:
                return list_of(y.extract_info(url, download=False))
        if kind == "program":
            head = list(where) if isinstance(where, (list, tuple)) else [where]
            args = head + ["--flat-playlist", "-J", "--no-playlist", "--no-warnings",
                           "--playlist-end", str(LIST_LIMIT + 1), "--socket-timeout", "20",
                           "--extractor-retries", "1", "--", url]
            return list_of(json.loads(_output_of(args, cancel)))
    except Exception:
        return None
    return None


def _output_of(command, cancel, limit=90):
    """What a command prints; ended when cancelled or after `limit` seconds."""
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, errors="replace", **flags)
    end = time.monotonic() + limit
    try:
        while True:
            try:
                return proc.communicate(timeout=0.2)[0]
            except subprocess.TimeoutExpired:
                if (cancel is not None and cancel.is_set()) or time.monotonic() > end:
                    return ""
    finally:
        _kill_tree(proc)


def module_version():
    try:
        import yt_dlp                      # noqa: F401
        from yt_dlp.version import __version__
        return __version__
    except Exception:
        return ""


# The official program, for builds that have no yt-dlp. Sites change often, so
# it is downloaded (and updated) on request instead of being packed into Srboli.
RELEASE = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
ASSETS = {("Linux", "x86_64"): "yt-dlp_linux", ("Linux", "aarch64"): "yt-dlp_linux_aarch64",
          ("Windows", "AMD64"): "yt-dlp.exe", ("Darwin", "x86_64"): "yt-dlp_macos",
          ("Darwin", "arm64"): "yt-dlp_macos"}


def asset_for(system=None, machine=None):
    """The download for this computer, or None (phones, unusual chips)."""
    if "ANDROID_ARGUMENT" in os.environ:
        return None
    return ASSETS.get((system or platform.system(), machine or platform.machine()))


def own_program():
    """Where Srboli keeps the copy it downloaded."""
    import app_data
    name = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
    return os.path.join(app_data.get_data_dir(), "tools", name)


def program_path():
    own = own_program()
    if os.path.isfile(own):
        return own
    return shutil.which("yt-dlp") or shutil.which("yt-dlp.exe") or ""


def install_program(progress=None, cancelled=lambda: False, base=RELEASE, asset=None):
    """Download the newest release, checked against its published checksum."""
    asset = asset or asset_for()
    if not asset:
        raise RuntimeError("There is no yt-dlp program for this device.")
    target = own_program()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part, sums = target + ".part", target + ".sums"
    try:
        fetch(base + "SHA2-256SUMS", sums, cancelled=cancelled)
        with open(sums, encoding="utf-8") as f:
            listed = {p[1].lstrip("*"): p[0] for p in map(str.split, f) if len(p) == 2}
        if asset not in listed:
            raise RuntimeError("The release has no checksum for this program.")
        fetch(base + asset, part, listed[asset], progress, cancelled)
        os.chmod(part, 0o755)
        os.replace(part, target)
    except (OSError, FetchError) as e:
        raise RuntimeError(f"Couldn't download yt-dlp: {e}")
    finally:
        for leftover in (part, sums):
            if os.path.exists(leftover):
                os.remove(leftover)
    return target


def backend():
    """('module', version) | ('program', path) | ('', '') when yt-dlp is missing."""
    v = module_version()
    if v:
        return ("module", v)
    p = program_path()
    if p:
        return ("program", p)
    return ("", "")


def has_ffmpeg():
    return bool(shutil.which("ffmpeg"))


def js_runtime():
    """YouTube needs a JavaScript program to work out its links: 'deno', 'node' or ''."""
    if "ANDROID_ARGUMENT" in os.environ:
        return ""
    return next((n for n in ("deno", "node") if shutil.which(n)), "")


def missing_solver():
    """True when the yt-dlp module lacks the YouTube solver that yt-dlp[default] brings.
    Without it downloads are often refused (HTTP 403)."""
    return "ANDROID_ARGUMENT" not in os.environ and importlib.util.find_spec("yt_dlp_ejs") is None


def choices(ffmpeg):
    """The qualities offered: making an MP3 needs ffmpeg, so without it that one is left out."""
    return [label for label, (_sel, mode) in FORMATS.items() if ffmpeg or mode != "mp3"]


def install_hint(android=False):
    if android:
        return ("The video downloader needs yt-dlp, which is missing from this phone build. "
                "Use the computer version of Srboli.")
    return ("Videos need yt-dlp, a free program that does the downloading. Press "
            "Download yt-dlp below (or: pip install yt-dlp). ffmpeg is also needed "
            "to join HD video and sound.")


def format_for(label, ffmpeg=True):
    """(format selector, mode). Without ffmpeg separate streams can't be joined,
    so only ready-made single files are asked for."""
    sel, mode = FORMATS.get(label, FORMATS[DEFAULT_FORMAT])
    if not ffmpeg and mode not in ("audio", "mp3"):
        h = re.search(r"height<=(\d+)", sel)
        sel = f"b[height<={h.group(1)}]/b" if h else "b"
    return sel, mode


def module_options(out_dir, label, hook, ffmpeg=True, playlist=False, impersonate=False):
    sel, mode = format_for(label, ffmpeg)
    opts = {
        "format": sel,
        "outtmpl": os.path.join(out_dir, OUT_TEMPLATE),
        "noplaylist": not playlist,
        "progress_hooks": [hook],
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "restrictfilenames": False,
        # phone storage, USB sticks and Windows refuse : ? * " < > | in a name
        "windowsfilenames": True,
        "continuedl": True,
        "socket_timeout": 20,       # a dead connection must end, not wait for ever
        "retries": 3,
        "extractor_retries": 1,
    }
    if impersonate:
        from yt_dlp.networking.impersonate import ImpersonateTarget
        opts["impersonate"] = ImpersonateTarget.from_str(BROWSER)
    if js_runtime() == "node":      # yt-dlp only looks for deno by itself
        opts["js_runtimes"] = {"node": {}}
    if mode in ("audio", "mp3") and ffmpeg:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio",
                                   "preferredcodec": "mp3" if mode == "mp3" else "m4a",
                                   "preferredquality": "192"}]
    elif ffmpeg:
        opts["merge_output_format"] = "mp4"
    return opts


def program_args(path, url, out_dir, label, ffmpeg=True, playlist=False, impersonate=False):
    sel, mode = format_for(label, ffmpeg)
    head = list(path) if isinstance(path, (list, tuple)) else [path]
    # --print alone silences yt-dlp: ask for the progress and the file names back
    args = head + ["--newline", "--progress", "--no-quiet", "--no-warnings",
            "--socket-timeout", "20", "--retries", "3", "--extractor-retries", "1", "-f", sel,
            "--windows-filenames",
            "-o", os.path.join(out_dir, OUT_TEMPLATE),
            "--print", "after_move:SRBOLI_FILE %(filepath)s",
            "--no-playlist" if not playlist else "--yes-playlist"]
    if mode == "mp3" and ffmpeg:
        args += ["-x", "--audio-format", "mp3", "--audio-quality", "192K"]
    elif mode == "audio" and ffmpeg:
        args += ["-x", "--audio-format", "m4a"]
    elif ffmpeg:
        args += ["--merge-output-format", "mp4"]
    if js_runtime() == "node":
        args += ["--js-runtimes", "node"]
    if impersonate:
        args += ["--impersonate", BROWSER]
    return args + ["--", url]


_PROG = re.compile(r"\[download\]\s+([\d.]+)%(?:\s+of\s+~?\s*([\d.]+\s*\w+))?"
                   r"(?:\s+at\s+([\d.]+\s*\w+/s))?(?:\s+ETA\s+([\d:]+))?")


def parse_progress(line):
    """A yt-dlp '--newline' progress line -> {'percent', 'size', 'speed', 'eta'} or None."""
    m = _PROG.search(line or "")
    if not m:
        return None
    return {"percent": float(m.group(1)), "size": (m.group(2) or "").replace(" ", ""),
            "speed": (m.group(3) or "").replace(" ", ""), "eta": m.group(4) or ""}


def _human(n):
    if not n:
        return ""
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024


def hook_progress(d):
    """A yt-dlp module progress-hook dict -> the same shape as parse_progress."""
    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
    done = d.get("downloaded_bytes") or 0
    pct = 100.0 * done / total if total else 0.0
    eta = d.get("eta")
    eta = f"{int(eta) // 60:02d}:{int(eta) % 60:02d}" if isinstance(eta, (int, float)) else ""
    spd = d.get("speed")
    return {"percent": min(pct, 100.0), "size": _human(total),
            "speed": (_human(spd) + "/s") if spd else "", "eta": eta}


def progress_text(p):
    bits = [f"{p['percent']:.0f}%"]
    if p.get("size"):
        bits.append("of " + p["size"])
    if p.get("speed"):
        bits.append(p["speed"])
    if p.get("eta"):
        bits.append("ETA " + p["eta"])
    return "  ".join(bits)


class Cancelled(Exception):
    pass


def in_process():
    """A download running inside Srboli cannot be stopped while it waits on the
    network, so the module is run as its own program where that is possible
    (not on Android, and not in a packed build, which has no Python to run)."""
    return "ANDROID_ARGUMENT" in os.environ or bool(getattr(sys, "frozen", False))


def _kill_tree(proc):
    """Stop yt-dlp and anything it started (ffmpeg)."""
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=0x08000000)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass
    if proc.poll() is None:
        proc.kill()


def remove_partial(destinations):
    """Delete what a cancelled run left half done. A finished video is kept."""
    for dest in destinations:
        names = [dest + ".part", dest + ".ytdl"] + glob.glob(glob.escape(dest) + ".part-*")
        if re.search(r"\.f[\w-]+\.\w+$", dest):      # one stream, not yet joined
            names.append(dest)
        for name in names:
            try:
                os.remove(name)
            except OSError:
                pass


def _run_program(command, on_progress, cancel, say):
    """Run yt-dlp and follow its output; Cancel ends it even while it is silent."""
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1, errors="replace", **flags)
    ended = threading.Event()

    def watch():
        while not ended.is_set():
            if cancel.wait(0.2):
                _kill_tree(proc)
                return
    if cancel is not None:
        threading.Thread(target=watch, daemon=True).start()
    path, last_err, destinations = "", "", []
    try:
        for line in proc.stdout:
            line = line.rstrip()
            if line.startswith("SRBOLI_FILE "):
                path = line[len("SRBOLI_FILE "):]
                continue
            if line.startswith("[download] Destination: "):
                destinations.append(line[len("[download] Destination: "):])
            p = parse_progress(line)
            if p and on_progress:
                on_progress(p)
            elif line.startswith("ERROR"):
                last_err = line
            elif line and not p:
                say(line[:400])
        code = proc.wait()
    finally:
        ended.set()
        _kill_tree(proc)
    if cancel is not None and cancel.is_set():
        if not getattr(cancel, "keep_partial", False):     # Pause: Continue picks it up
            remove_partial(destinations)
        raise Cancelled()
    if code != 0:
        raise RuntimeError(_short_error(last_err or "yt-dlp stopped with an error."))
    return path


class _TextStream:
    """A stream without `.buffer`, so yt-dlp writes text to it as it should."""

    def __init__(self, stream):
        self._stream = stream

    def write(self, text):
        return self._stream.write(text)

    def flush(self):
        self._stream.flush()

    def isatty(self):
        return False


def fix_streams():
    """Android's log stream has a `buffer` that is a plain string; yt-dlp takes it for
    the byte stream underneath and fails with "'str' object has no attribute 'write'"."""
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name)
        if isinstance(getattr(stream, "buffer", None), str):
            setattr(sys, name, _TextStream(stream))


# Some sites turn away anything that doesn't look like a web browser. yt-dlp can
# pose as one with the curl_cffi module (its downloadable program has it built in,
# the phone app carries it on 64-bit phones).
BROWSER = "chrome"
_REFUSED = re.compile(r"HTTP (Error )?(403|410)\b")


def can_impersonate(kind):
    """The module needs curl_cffi beside it; a program is simply tried."""
    return kind == "program" or importlib.util.find_spec("curl_cffi") is not None


def download(url, out_dir, label=DEFAULT_FORMAT, on_progress=None, cancel=None,
             on_line=None, playlist=False):
    """Download one link into out_dir. Blocking: run it in a thread.
    on_progress(dict) gets progress (see parse_progress), on_line(text) status lines,
    cancel is a threading.Event. Returns the saved file path ('' if unknown).
    A site that refuses the request is asked once more, posing as a browser.
    Raises Cancelled, RuntimeError (with yt-dlp's message) or OSError."""
    say = on_line or (lambda t: None)

    def attempt(impersonate):
        return _download(url, out_dir, label, on_progress, cancel, say, playlist,
                         impersonate)

    try:
        return attempt(False)
    except RuntimeError as e:
        if not _REFUSED.search(str(e)):
            raise
        kind = backend()[0]
        if not can_impersonate(kind):
            if kind == "module" and "ANDROID_ARGUMENT" not in os.environ \
                    and not getattr(sys, "frozen", False):
                raise RuntimeError(f"{e} Installing curl_cffi may fix this: "
                                   "pip install curl_cffi")
            raise
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        say("The site refused. Trying again as a web browser...")
        try:
            return attempt(True)
        except RuntimeError as again:
            if "mpersonat" in str(again):   # it couldn't pose: the refusal is the news
                raise e
            raise


def _download(url, out_dir, label, on_progress, cancel, say, playlist, impersonate):
    url = clean_url(url)
    if not url:
        raise ValueError("That doesn't look like a link (it should start with https://).")
    os.makedirs(out_dir, exist_ok=True)
    kind, where = backend()
    ff = has_ffmpeg()
    if kind == "module" and not in_process():
        kind, where = "program", [sys.executable, "-m", "yt_dlp"]
    if kind == "module":
        import yt_dlp
        fix_streams()
        saved = []

        def hook(d):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if d.get("status") == "downloading" and on_progress:
                on_progress(hook_progress(d))
            elif d.get("status") == "finished":
                saved.append(d.get("filename") or "")
                say("Download finished, tidying up...")

        try:
            with yt_dlp.YoutubeDL(module_options(out_dir, label, hook, ff, playlist,
                                                  impersonate)) as y:
                info = y.extract_info(url, download=True)
                path = ""
                if info:
                    req = info.get("requested_downloads") or []
                    path = (req[-1].get("filepath") if req else "") or y.prepare_filename(info)
                return path or (saved[-1] if saved else "")
        except Cancelled:
            raise
        except Exception as e:
            if isinstance(getattr(e, "exc_info", [None, None])[1], Cancelled) or \
                    "Cancelled" in type(e).__name__:
                raise Cancelled()
            raise RuntimeError(_short_error(str(e)))
    if kind == "program":
        return _run_program(program_args(where, url, out_dir, label, ff, playlist,
                                         impersonate),
                            on_progress, cancel, say)
    raise RuntimeError(install_hint())


def _short_error(msg):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", msg or "").strip()
    msg = re.sub(r"^ERROR:\s*", "", msg)
    if "Unsupported URL" in msg:
        return "That site isn't supported by yt-dlp."
    if "Private video" in msg or "Sign in" in msg:
        return "That video needs a login or is private - it can't be downloaded here."
    if "HTTP Error 403" in msg:
        return "The site refused the download (HTTP 403). Updating yt-dlp often fixes this."
    return msg[:300] or "The download failed."
