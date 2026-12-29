# core/integrity.py - is a file damaged? It is read the way the program that uses it would
# read it. Nothing is changed or repaired. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import gzip
import importlib
import json
import os
import shutil
import subprocess
import tarfile
import warnings
import zipfile
from urllib.request import pathname2url

OK, DAMAGED, UNKNOWN = "ok", "damaged", "unknown"
MEDIA = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".mp3", ".flac", ".ogg", ".opus", ".wav",
         ".m4a", ".aac", ".wmv", ".flv")


class Stopped(Exception):
    pass


def _optional(name):
    """A part of Python some builds leave out (the Android one has no lzma), or None.
    Imported only when needed: at the top it kept the whole tool from opening."""
    try:
        return importlib.import_module(name)
    except ImportError:
        return None


def _zeros(path, cancelled):
    with open(path, "rb") as f:
        while True:
            block = f.read(1 << 20)
            if not block:
                return True
            if block.count(0) != len(block):
                return False
            if cancelled():
                raise Stopped


def _drain(stream, cancelled):
    while stream.read(1 << 20):
        if cancelled():
            raise Stopped


def _picture(path, cancelled):
    from PIL import Image
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with Image.open(path) as img:
            img.verify()                    # checksums (PNG) without decoding
        with Image.open(path) as img:
            for n in range(getattr(img, "n_frames", 1)):
                img.seek(n)
                img.load()                  # decodes: a cut-off picture fails here
                if cancelled():
                    raise Stopped
    return "Every pixel could be read."


def _zip(path, cancelled):
    with zipfile.ZipFile(path) as z:
        for kind, needs in ((zipfile.ZIP_BZIP2, "bz2"), (zipfile.ZIP_LZMA, "lzma")):
            if any(i.compress_type == kind for i in z.infolist()) and _optional(needs) is None:
                return None
        if any(i.flag_bits & 1 for i in z.infolist()):
            return None                     # locked: can't be read through without the password
        for info in z.infolist():
            with z.open(info) as part:      # reading checks each file's checksum
                _drain(part, cancelled)
        return f"All {len(z.infolist())} parts match their checksums."


def _tar(path, cancelled):
    count = 0
    with tarfile.open(path) as t:
        for member in t:
            if member.isfile():
                _drain(t.extractfile(member), cancelled)
            count += 1
            if cancelled():
                raise Stopped
    return f"All {count} entries could be read."


def _packed(opener):
    def check(path, cancelled):
        with opener(path, "rb") as f:
            _drain(f, cancelled)
        return "It unpacks to the end."
    return check


def _pdf(path, cancelled):
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - 2048))
        if b"%%EOF" not in f.read():
            raise ValueError("the end of the document is missing")
    try:
        from pypdf import PdfReader
    except ImportError:
        return "It starts and ends as a PDF should."
    reader = PdfReader(path, strict=False)
    if reader.is_encrypted:
        return None
    for page in reader.pages:
        page.get_contents()
        if cancelled():
            raise Stopped
    return f"All {len(reader.pages)} pages could be opened."


def _database(path, cancelled):
    sqlite3 = _optional("sqlite3")
    if sqlite3 is None:
        return None
    con = sqlite3.connect(f"file:{pathname2url(os.path.abspath(path))}?mode=ro", uri=True)
    try:
        found = con.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        con.close()
    if found != "ok":
        raise ValueError(found)
    return "The database passes its own check."


def _json(path, cancelled):
    if os.path.getsize(path) > 50 * 1024 * 1024:
        return None
    with open(path, encoding="utf-8-sig") as f:
        json.load(f)
    return "It is valid JSON."


def _declared(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    done = subprocess.run([ffprobe, "-v", "quiet", "-show_entries", "format=duration",
                           "-of", "csv=p=0", path], capture_output=True, timeout=30)
    try:
        return float(done.stdout.decode().strip())
    except ValueError:
        return None


def _played(progress):
    times = [x.partition(b"=")[2] for x in progress.splitlines() if x.startswith(b"out_time_us=")]
    try:
        return int(times[-1]) / 1e6
    except (IndexError, ValueError):
        return None


def _media(path, cancelled):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    run = subprocess.Popen([ffmpeg, "-v", "error", "-nostdin", "-i", path, "-progress", "pipe:1",
                            "-f", "null", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    while True:
        try:
            progress, errors = run.communicate(timeout=0.5)
            break
        except subprocess.TimeoutExpired:
            if cancelled():
                run.kill()
                run.communicate()
                raise Stopped
    lines = [x for x in errors.decode("utf-8", "replace").splitlines() if x.strip()]
    if run.returncode or lines:
        raise ValueError(lines[0][:160] if lines else "it could not be decoded")
    # a cut-off file can decode quietly: compare with the length it says it has
    said, played = _declared(path), _played(progress)
    if said and played is not None and played < said * 0.95 - 0.5:
        raise ValueError(f"it says it lasts {said:.0f} s but only {played:.0f} s are there")
    return "The whole of it plays without errors."


def _checker(path, head):
    """By what the file says it is at its start, else by its name."""
    name = path.lower()
    if head.startswith((b"\xff\xd8", b"\x89PNG", b"GIF8", b"BM", b"II*\x00", b"MM\x00*")) \
            or head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return _picture
    if head.startswith(b"PK\x03\x04"):
        return _zip
    if head.startswith(b"%PDF"):
        return _pdf
    if head.startswith(b"SQLite format 3\x00"):
        return _database
    packer = "lzma" if head.startswith(b"\xfd7zXZ\x00") else \
             "bz2" if head.startswith(b"BZh") else None
    if packer and _optional(packer) is None:
        return None                 # this device can't unpack it: not the file's fault
    if name.endswith((".tar", ".tar.gz", ".tgz", ".tar.xz", ".tar.bz2")):
        return _tar
    if head.startswith(b"\x1f\x8b"):
        return _packed(gzip.open)
    if packer:
        return _packed(_optional(packer).open)
    if name.endswith(".json"):
        return _json
    if name.endswith(MEDIA):
        return _media
    # the name promises a kind that the start of the file does not show
    if name.endswith((".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")):
        return _picture
    if name.endswith((".zip", ".docx", ".xlsx", ".pptx", ".odt", ".apk", ".jar")):
        return _zip
    if name.endswith(".pdf"):
        return _pdf
    return None


def check(path, cancelled=lambda: False):
    """(OK | DAMAGED | UNKNOWN, what was found)."""
    try:
        if os.path.getsize(path) == 0:
            return DAMAGED, "The file is empty."
        with open(path, "rb") as f:
            head = f.read(16)
        if not head.strip(b"\x00") and _zeros(path, cancelled):
            return DAMAGED, ("It holds nothing but zeros, the usual sign of a copy or "
                             "download that was interrupted.")
        how = _checker(path, head)
        if how is None:
            return UNKNOWN, "Srboli has no way to test this kind of file."
        said = how(path, cancelled)
        if said is None:
            return UNKNOWN, "It can't be tested here (locked, very large, or ffmpeg is missing)."
        return OK, said
    except Stopped:
        return UNKNOWN, "Stopped."
    except PermissionError:
        return UNKNOWN, "No permission to read it."
    except Exception as e:                  # anything a reader trips on is the damage
        return DAMAGED, f"It could not be read through: {str(e)[:160] or type(e).__name__}"


FOLDER_LIMIT = 2000


def check_folder(folder, progress=None, cancelled=lambda: False):
    """Every file under `folder` -> a readable report, damaged files first."""
    paths = []
    for base, dirs, names in os.walk(folder):
        dirs.sort()
        paths += [os.path.join(base, n) for n in sorted(names)]
        if len(paths) > FOLDER_LIMIT:
            break
    more, paths = len(paths) > FOLDER_LIMIT, paths[:FOLDER_LIMIT]
    bad, sound, untested, done = [], 0, 0, 0
    for path in paths:
        if cancelled():
            break
        if not os.path.isfile(path):                    # links to nowhere, pipes
            continue
        state, why = check(path, cancelled)
        done += 1
        if state == DAMAGED:
            bad.append(f"{os.path.relpath(path, folder)}\n    {why}")
        elif state == OK:
            sound += 1
        else:
            untested += 1
        if progress:
            progress(done, len(paths))
    head = (f"{len(bad)} damaged, {sound} sound, {untested} not testable "
            f"(of {done} files looked at)")
    if cancelled():
        head += ". Stopped early."
    elif more:
        head += f". Only the first {FOLDER_LIMIT} files were looked at."
    return head + ("\n\n" + "\n".join(bad) if bad else "")
