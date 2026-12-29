# core/file_search_core.py - find files under a folder by name, contents, size and date.
# Looks inside plain text, Word / OpenDocument / Excel / PowerPoint files and PDFs.
# Reading is limited (big files, long PDFs) so a large folder can't freeze anything, and
# the result says what was left out. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import codecs
import fnmatch
import os
import re
import zipfile

LIMIT = 500                          # results kept
MAX_READ = 20_000_000                # bigger files are not looked inside
PDF_PAGES = 200
LINE = 1 << 16                       # a "line" longer than this is read in pieces
OFFICE = {".docx": r"word/.*\.xml", ".xlsx": r"xl/(sharedStrings|worksheets/.*)\.xml",
          ".pptx": r"ppt/slides/.*\.xml", ".odt": r"content\.xml",
          ".ods": r"content\.xml", ".odp": r"content\.xml"}
_PARAGRAPH = re.compile(r"</(w:p|text:p|text:h|a:p|row|si)>")
_TAG = re.compile(r"<[^>]*>")


class Result:
    def __init__(self):
        self.hits = []               # [(path, size, mtime, found text or "")]
        self.looked = 0              # files checked
        self.unread = 0              # too big, locked or damaged to look inside
        self.stopped = ""            # "", "cancelled" or "limit"


def name_matches(name, wanted):
    """Part of the name, or a pattern when it has * or ?. Case doesn't count."""
    name, wanted = name.casefold(), wanted.casefold()
    if "*" in wanted or "?" in wanted:
        return fnmatch.fnmatchcase(name, wanted)
    return wanted in name


def _around(line, at, length):
    start = max(0, at - 30)
    piece = " ".join(line[start:at + length + 50].split())
    return ("..." if start else "") + piece


def _in_lines(lines, wanted):
    for number, line in enumerate(lines, 1):
        at = line.casefold().find(wanted)
        if at >= 0:
            return f"line {number}: {_around(line, at, len(wanted))}"
    return None


def _text_lines(path):
    """The lines of a text file, or None for a program, picture or other binary."""
    with open(path, "rb") as f:
        head = f.read(4096)
    if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    elif b"\0" in head:
        return None
    else:
        encoding = "utf-8-sig"

    def lines():
        with open(path, encoding=encoding, errors="replace") as f:
            while True:
                line = f.readline(LINE)
                if not line:
                    return
                yield line
    return lines()


def _office_text(path, members):
    wanted = re.compile(members)
    with zipfile.ZipFile(path) as z:
        total = 0
        for info in z.infolist():
            if not wanted.fullmatch(info.filename):
                continue
            total += info.file_size
            if total > MAX_READ * 3:                      # a "zip bomb" stops here
                return
            xml = z.read(info).decode("utf-8", "replace")
            for part in _PARAGRAPH.sub("\n", xml).split("\n"):
                text = _TAG.sub("", part)
                if text:
                    yield text


def look_inside(path, wanted):
    """-> where `wanted` (lower case) was found, "" if it isn't there, None if the file
    can't be looked inside."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            import pypdf
            reader = pypdf.PdfReader(path)
            for number, page in enumerate(reader.pages[:PDF_PAGES], 1):
                text = page.extract_text() or ""
                at = text.casefold().find(wanted)
                if at >= 0:
                    return f"page {number}: {_around(text, at, len(wanted))}"
            return ""
        if ext in OFFICE:
            found = _in_lines(_office_text(path, OFFICE[ext]), wanted)
            return found.split(": ", 1)[1] if found else ""
        lines = _text_lines(path)
        if lines is None:
            return ""
        return _in_lines(lines, wanted) or ""
    except Exception:                  # locked, damaged, encrypted: say it was skipped
        return None


def search(root, name="", text="", min_size=0, max_size=0, newer_than=0, hidden=False,
           progress=None, cancelled=None, limit=LIMIT):
    """All the given conditions must hold. max_size 0 = no upper limit; newer_than is a
    time stamp. progress(looked, found) is called now and then."""
    root = os.path.abspath(os.path.expanduser(root))
    if not os.path.isdir(root):
        raise NotADirectoryError("That isn't a folder.")
    name, text = name.strip(), text.casefold()
    result = Result()
    stack = [root]
    seen = 0
    while stack and not result.stopped:
        folder = stack.pop()
        try:
            with os.scandir(folder) as it:
                entries = sorted(it, key=lambda e: e.name.casefold())
        except OSError:
            result.unread += 1
            continue
        below = []
        for entry in entries:
            seen += 1
            if seen % 100 == 0 and progress:
                progress(result.looked, len(result.hits))
            if cancelled and cancelled():
                result.stopped = "cancelled"
                break
            try:
                if entry.is_symlink() or (not hidden and entry.name.startswith(".")):
                    continue
                is_dir = entry.is_dir(follow_symlinks=False)
                if is_dir:
                    below.append(entry.path)
                elif not entry.is_file(follow_symlinks=False):
                    continue
                # folders are results only when nothing but the name is asked about
                if is_dir and (not name or text or min_size or max_size or newer_than):
                    continue
                st = entry.stat(follow_symlinks=False)
            except OSError:
                result.unread += 1
                continue
            if not is_dir:
                result.looked += 1
            if name and not name_matches(entry.name, name):
                continue
            size = 0 if is_dir else st.st_size
            if size < min_size or (max_size and size > max_size) or st.st_mtime < newer_than:
                continue
            found = ""
            if text:
                if size > MAX_READ:
                    result.unread += 1
                    continue
                found = look_inside(entry.path, text)
                if found is None:
                    result.unread += 1
                if not found:
                    continue
            result.hits.append((entry.path + (os.sep if is_dir else ""), size,
                                st.st_mtime, found))
            if len(result.hits) >= limit:
                result.stopped = "limit"
                break
        stack.extend(reversed(below))
    return result
