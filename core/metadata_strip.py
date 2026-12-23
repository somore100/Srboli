# core/metadata_strip.py - remove hidden data from a JPEG, PNG or WebP without touching the
# picture: nothing is decoded or compressed again. Camera, date, place, comments, editing
# history and anything tacked on after the picture are dropped. What is needed to SHOW it
# stays: the colour profile, and the one number saying which way up it goes. No Kivy.
import os
import struct
import zlib

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
# chunks that decide what the picture looks like (and the animation ones)
PNG_KEEP = {b"IHDR", b"PLTE", b"IDAT", b"IEND", b"tRNS", b"gAMA", b"cHRM", b"sRGB", b"iCCP",
            b"sBIT", b"cICP", b"mDCv", b"cLLi", b"pHYs", b"bKGD", b"acTL", b"fcTL", b"fdAT"}
WEBP_KEEP = {b"VP8 ", b"VP8L", b"VP8X", b"ALPH", b"ANIM", b"ANMF", b"ICCP"}


class StripError(ValueError):
    pass


def _orientation(tiff):
    """The Orientation number (2..8) in a block of EXIF, else None."""
    try:
        order = {b"II": "<", b"MM": ">"}[tiff[:2]]
        ifd = struct.unpack(order + "I", tiff[4:8])[0]
        count = struct.unpack(order + "H", tiff[ifd:ifd + 2])[0]
        for i in range(count):
            entry = tiff[ifd + 2 + 12 * i:ifd + 14 + 12 * i]
            if struct.unpack(order + "H", entry[:2])[0] == 0x0112:
                value = struct.unpack(order + "H", entry[8:10])[0]
                return value if 2 <= value <= 8 else None
    except (KeyError, struct.error):
        pass
    return None


def _only_orientation(value):
    """EXIF that says which way up, and nothing else."""
    return (b"MM\x00\x2a" + struct.pack(">IH", 8, 1)
            + struct.pack(">HHIHH", 0x0112, 3, 1, value, 0) + struct.pack(">I", 0))


def _jpeg(data):
    out, turn, i, n = [], None, 2, len(data)
    while i + 1 < n:
        if data[i] != 0xFF:
            raise StripError("this JPEG is damaged")
        marker = data[i + 1]
        if marker == 0xFF:                              # padding
            i += 1
            continue
        if marker == 0xD9:                              # end: what follows is not the picture
            out.append(b"\xff\xd9")
            break
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            out.append(data[i:i + 2])
            i += 2
            continue
        if i + 4 > n:
            raise StripError("this JPEG is cut short")
        end = i + 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        if end > n:
            raise StripError("this JPEG is cut short")
        body = data[i + 4:end]
        if marker == 0xE1 and body.startswith(b"Exif\x00\x00"):
            turn = turn or _orientation(body[6:])
        keep = not (0xE0 <= marker <= 0xEF or marker == 0xFE)       # not an APPn or comment
        keep = keep or marker == 0xE0 and body.startswith(b"JFIF\x00")
        keep = keep or marker == 0xE2 and body.startswith(b"ICC_PROFILE\x00")
        keep = keep or marker == 0xEE and body.startswith(b"Adobe")   # how to read the colours
        if keep:
            out.append(data[i:end])
        i = end
        if marker == 0xDA:                              # the picture itself, up to a marker
            j = i
            while True:
                j = data.find(b"\xff", j)
                if j < 0 or j + 1 >= n:
                    raise StripError("this JPEG is cut short")
                if data[j + 1] == 0 or 0xD0 <= data[j + 1] <= 0xD7:
                    j += 2
                elif data[j + 1] == 0xFF:
                    j += 1
                else:
                    break
            out.append(data[i:j])
            i = j
    if not out or out[-1] != b"\xff\xd9":
        raise StripError("this JPEG is cut short")
    if turn:
        exif = b"Exif\x00\x00" + _only_orientation(turn)
        at = 1 if out and out[0][:2] == b"\xff\xe0" else 0
        out.insert(at, b"\xff\xe1" + struct.pack(">H", len(exif) + 2) + exif)
    return b"\xff\xd8" + b"".join(out)


def _png_chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _png(data):
    out, turn, i = [], None, 8
    while True:
        if i + 12 > len(data):
            raise StripError("this PNG is cut short")
        length = struct.unpack(">I", data[i:i + 4])[0]
        kind, end = data[i + 4:i + 8], i + 12 + length
        if end > len(data):
            raise StripError("this PNG is cut short")
        if kind == b"eXIf":
            turn = _orientation(data[i + 8:end - 4])
        elif kind in PNG_KEEP:
            out.append(data[i:end])
        i = end
        if kind == b"IEND":
            break
    if turn:
        out.insert(1, _png_chunk(b"eXIf", _only_orientation(turn)))
    return PNG_MAGIC + b"".join(out)


def _webp_chunk(kind, body):
    return kind + struct.pack("<I", len(body)) + body + b"\x00" * (len(body) & 1)


def _webp(data):
    chunks, turn, i = [], None, 12
    total = min(len(data), 8 + struct.unpack("<I", data[4:8])[0])
    while i + 8 <= total:
        kind, length = data[i:i + 4], struct.unpack("<I", data[i + 4:i + 8])[0]
        if i + 8 + length > total:
            raise StripError("this WebP is cut short")
        body = data[i + 8:i + 8 + length]
        if kind == b"EXIF":
            turn = _orientation(body[6:] if body.startswith(b"Exif\x00\x00") else body)
        elif kind in WEBP_KEEP:
            chunks.append((kind, body))
        i += 8 + length + (length & 1)
    out = []
    for kind, body in chunks:
        if kind == b"VP8X":
            flags = body[0] & ~0x0C                     # no EXIF, no XMP ...
            if turn:
                flags |= 0x08                           # ... but the way-up number
            body = bytes([flags]) + body[1:]
        out.append(_webp_chunk(kind, body))
    if turn and any(k == b"VP8X" for k, _ in chunks):
        out.append(_webp_chunk(b"EXIF", _only_orientation(turn)))
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def stripped(data):
    """The same picture without its hidden data."""
    if data[:2] == b"\xff\xd8":
        return _jpeg(data)
    if data[:8] == PNG_MAGIC:
        return _png(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp(data)
    raise StripError("only JPEG, PNG and WebP pictures can be cleaned")


def strip_file(path):
    """Clean the file in place. A failure leaves it as it was."""
    with open(path, "rb") as f:
        clean = stripped(f.read())
    tmp = os.path.join(os.path.dirname(os.path.abspath(path)),
                       f".{os.path.basename(path)}.srboli-part")
    try:
        with open(tmp, "wb") as f:
            f.write(clean)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
