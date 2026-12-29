# Cleaning a picture: hidden data goes; pixels, colours and the way up stay.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import io
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image, ImageCms, ImageOps, PngImagePlugin     # noqa: E402
from core import metadata_strip as ms                          # noqa: E402

ICC = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
SECRET = b"SECRETplace"


def picture(mode="RGB"):
    img = Image.new(mode, (64, 40), (200, 30, 30) if mode == "RGB" else (200, 30, 30, 120))
    img.paste((20, 120, 220) if mode == "RGB" else (20, 120, 220, 255), (0, 0, 20, 10))
    return img


def exif(turn):
    e = Image.Exif()
    e[0x010F] = "SECRETplace cameras"
    e[0x0112] = turn
    return e.tobytes()


def saved(fmt, turn, mode="RGB", **kw):
    buf = io.BytesIO()
    picture(mode).save(buf, fmt, exif=exif(turn), icc_profile=ICC, **kw)
    return buf.getvalue()


def look(data):
    img = Image.open(io.BytesIO(data))
    img.load()
    return img


def same(before, after, turn):
    a, b = look(before), look(after)
    assert b.info.get("icc_profile") == ICC, "colour profile lost"
    assert b.getexif().get(0x0112, 1) == turn
    assert 0x010F not in b.getexif()
    assert a.tobytes() == b.tobytes(), "pixels changed"
    assert ImageOps.exif_transpose(a).size == ImageOps.exif_transpose(b).size
    assert SECRET not in after


note = PngImagePlugin.PngInfo()
note.add_text("Comment", "SECRETplace")
note.add_itxt("XML:com.adobe.xmp", "<x>SECRETplace</x>")
jpg = saved("JPEG", 6, comment=SECRET, xmp=b"<x>SECRETplace</x>")
cases = [("jpeg", jpg, 6),
         ("jpeg upright", saved("JPEG", 1), 1),
         ("progressive jpeg with a video tacked on", saved("JPEG", 8, progressive=True) + SECRET * 9, 8),
         ("png", saved("PNG", 3, pnginfo=note), 3),
         ("png with alpha", saved("PNG", 1, mode="RGBA"), 1),
         ("webp", saved("WEBP", 6, mode="RGBA", xmp=b"<x>SECRETplace</x>"), 6)]
for name, data, turn in cases:
    assert SECRET in data, name
    clean = ms.stripped(data)
    same(data, clean, turn)
    assert ms.stripped(clean) == clean, name            # cleaning twice changes nothing

# a file that isn't a picture, or is cut short, is left exactly as it was
for bad in (b"GIF89a....", jpg[:len(jpg) // 2], saved("PNG", 1)[:-20]):
    path = os.path.join(tempfile.mkdtemp(), "x.jpg")
    with open(path, "wb") as f:
        f.write(bad)
    try:
        ms.strip_file(path)
    except ms.StripError:
        pass
    else:
        raise AssertionError("should have refused")
    with open(path, "rb") as f:
        assert f.read() == bad
    assert os.listdir(os.path.dirname(path)) == ["x.jpg"]

path = os.path.join(tempfile.mkdtemp(), "photo.jpg")
with open(path, "wb") as f:
    f.write(jpg)
ms.strip_file(path)
with open(path, "rb") as f:
    assert f.read() == ms.stripped(jpg)
print("metadata strip: OK")
