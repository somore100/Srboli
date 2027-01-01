# core/svg_core.py - turn an SVG drawing into pixels, for viewing and converting.
# Computers use resvg (resvg_py), phones use AndroidSVG. No Kivy.
# The file is handed over as text, so it cannot pull in files that lie next to it.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import gzip
import io
import os
import re
import tempfile

EXTENSIONS = (".svg", ".svgz")
MAX_SIDE = 8192                         # the biggest picture we will make
MAX_BYTES = 20 * 1024 * 1024            # of SVG text, also after unpacking an .svgz
UNITS = {"": 1, "px": 1, "pt": 96 / 72, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4,
         "q": 96 / 101.6, "em": 16, "ex": 8}


def is_svg(name):
    return (name or "").lower().endswith(EXTENSIONS)


def _phone():
    return "ANDROID_ARGUMENT" in os.environ


def read_text(path):
    opener = gzip.open if path.lower().endswith(".svgz") else open
    with opener(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("This SVG is too large to draw (over 20 MB).")
    return data.decode("utf-8-sig", errors="replace")


def _length(text):
    found = re.fullmatch(r"\s*([0-9]*\.?[0-9]+(?:[eE][+-]?\d+)?)\s*([a-zA-Z]*)\s*", text or "")
    if not found or found[2].lower() not in UNITS:
        return 0                        # missing, or relative ("100%")
    return float(found[1]) * UNITS[found[2].lower()]


def natural_size(text):
    """(width, height) the drawing asks for, from its <svg> tag."""
    tag = re.search(r"<(?:\w+:)?svg\b((?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>", text)
    if not tag:
        raise ValueError("This is not an SVG drawing.")
    attrs = {k: a or b for k, a, b in re.findall(r"([\w:-]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag[1])}
    width, height = _length(attrs.get("width")), _length(attrs.get("height"))
    box = re.split(r"[\s,]+", attrs.get("viewBox", "").strip())
    try:
        box_w, box_h = float(box[2]), float(box[3])
    except (IndexError, ValueError):
        box_w = box_h = 0
    if box_w > 0 and box_h > 0:
        if width and not height:
            height = width * box_h / box_w
        elif height and not width:
            width = height * box_w / box_h
        elif not width:
            width, height = box_w, box_h
    return width or 300, height or 150          # what a browser gives an unsized one


def fit(natural, width=None, max_side=MAX_SIDE):
    """The pixel size to draw at: `width` wide (else as asked for), no side over max_side."""
    w, h = natural
    if width:
        w, h = width, h * width / w
    scale = min(1.0, max_side / max(w, h))
    return max(1, round(w * scale)), max(1, round(h * scale))


def available():
    """None if SVG can be drawn here, else why not."""
    if _phone():
        return None
    try:
        import resvg_py  # noqa: F401
    except ImportError:
        return "SVG needs the resvg_py package: pip install resvg_py"
    return None


def prepare():
    """Phones: call once from the app's own thread. A background thread cannot find
    a library's Java class unless it has been looked up before."""
    if _phone():
        try:
            from jnius import autoclass
            autoclass("com.caverock.androidsvg.SVG")
        except Exception as e:
            print(f"SVG library: {e}")


def render(path, width=None, max_side=MAX_SIDE, long_side=None):
    """(PIL RGBA picture, the drawing's own (width, height)). `long_side` draws it that
    big either way, up or down. ValueError says why not."""
    text = read_text(path)
    natural = natural_size(text)
    if long_side:
        width = max(1, round(natural[0] * long_side / max(natural)))
    size = fit(natural, width, max_side)
    try:
        picture = (_render_android if _phone() else _render_desktop)(text, natural, size)
    except ImportError:
        raise ValueError("SVG needs the resvg_py package: pip install resvg_py")
    except ValueError:
        raise
    except BaseException as e:              # resvg's own crashes are not Exceptions
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        raise ValueError(f"This SVG could not be drawn ({e}).")
    return picture, (round(natural[0]), round(natural[1]))


def _render_desktop(text, natural, size):
    import resvg_py
    from PIL import Image
    data = resvg_py.svg_to_bytes(svg_string=text, width=size[0], height=size[1])
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def _render_android(text, natural, size):
    from jnius import autoclass
    from PIL import Image
    SVG = autoclass("com.caverock.androidsvg.SVG")
    SVG.setInternalEntitiesEnabled(False)       # no entities that unfold without end
    drawing = SVG.getFromString(text)
    if drawing.getDocumentViewBox() is None:    # without one it would not scale
        drawing.setDocumentViewBox(0.0, 0.0, float(natural[0]), float(natural[1]))
    drawing.setDocumentWidth(float(size[0]))
    drawing.setDocumentHeight(float(size[1]))
    Bitmap = autoclass("android.graphics.Bitmap")
    bitmap = Bitmap.createBitmap(size[0], size[1], autoclass("android.graphics.Bitmap$Config").ARGB_8888)
    drawing.renderToCanvas(autoclass("android.graphics.Canvas")(bitmap))
    handle, temp = tempfile.mkstemp(suffix=".png")
    os.close(handle)
    try:
        out = autoclass("java.io.FileOutputStream")(temp)
        bitmap.compress(autoclass("android.graphics.Bitmap$CompressFormat").PNG, 100, out)
        out.close()
        with Image.open(temp) as im:
            return im.convert("RGBA")
    finally:
        bitmap.recycle()
        os.remove(temp)
