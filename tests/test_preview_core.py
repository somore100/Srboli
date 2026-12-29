# tests/test_preview_core.py - what the file pickers show about a highlighted file
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import preview_core as p

d = tempfile.mkdtemp()
def w(name, data):
    path = os.path.join(d, name)
    with open(path, "wb") as f:
        f.write(data)
    return path

t = p.describe(w("notes.txt", b"first\nsecond\n" + b"x" * 300))
assert t["kind"] == "text" and t["text"].splitlines()[0] == "first", t
assert all(len(l) <= p.LINE_CHARS for l in t["text"].splitlines())
assert p.describe(w("noext", b"hello"))["kind"] == "text"              # no extension, still text
assert p.describe(w("blank.md", b"\n\n"))["text"] == "(empty)"
b = p.describe(w("data.bin", b"\0\1\2\3"))
assert b["kind"] == "other" and "BIN file" in b["info"], b
assert p.describe(w("clip.mp4", b"\0\0"))["info"].startswith("Video, 2.0 B".replace("2.0 B", "2 B"))
assert p.describe(w("big.txt", b"a\n" * 5000))["text"].count("\n") == p.TEXT_LINES - 1
assert p.describe(os.path.join(d, "gone"))["kind"] == "missing"
f = p.describe(d)
assert f["kind"] == "folder" and "items" in f["info"], f
assert p.size_text(1536) == "1.5 KB" and p.size_text(5) == "5 B"
try:
    from PIL import Image
    png = os.path.join(d, "pic.png")
    Image.new("RGB", (600, 300), "red").save(png)
    assert p.describe(png)["kind"] == "image"
    data = p.thumbnail_png(png, 100)
    import io
    im = Image.open(io.BytesIO(data))
    assert max(im.size) == 100 and im.size == (100, 50), im.size
    assert p.thumbnail_png(os.path.join(d, "notes.txt")) is None        # not a picture: no crash
except ImportError:
    pass
print("preview core OK")
