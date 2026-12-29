# tests/test_file_icons.py - icons and thumbnails for the file pickers
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io, os, sys, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import file_icons as f

assert f.category("a.MP4") == "video" and f.category("x.jpg") == "image" and f.category("d", True) == "folder"
assert f.category("noext") == "other" and f.category("a.py") == "code" and f.category("a.zip") == "archive"
from PIL import Image
for kind in list(f.COLORS):
    im = Image.open(io.BytesIO(f.icon_png(kind, 64)))
    assert im.size == (64, 64) and im.getbbox(), kind                    # drawn, not empty
d = tempfile.mkdtemp()
p = os.path.join(d, "a.png"); Image.new("RGB", (400, 200), "green").save(p)
got, ev = [], threading.Event()
t = f.Thumbs()
t.request(p, "image", 80, lambda png: (got.append(png), ev.set()))
assert ev.wait(5) and Image.open(io.BytesIO(got[0])).size == (80, 40)
got.clear(); ev.clear()
t.request(p, "image", 80, lambda png: (got.append(png), ev.set()))        # the second time comes from the cache
assert ev.wait(1) and got
skipped = []
t.request(p, "image", 70, lambda png: skipped.append(1), alive=lambda: False)   # a folder already left: no work
import time; time.sleep(0.4)
assert not skipped
assert t._pool and f.thumb_png(os.path.join(d, "none.png"), "image") is None
assert f.can_thumb("image") and not f.can_thumb("audio")
print("file icons OK")
