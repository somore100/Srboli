# core/drawing_core.py - the picture behind the Drawing screen. Pure Python (Pillow only
# to save). Points are pixels from the TOP-LEFT of the picture.
#
# The picture is a list of strokes; undo/redo move strokes between two lists, so
# "Clear" is just another stroke (a marker) and can be undone too.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math
import os
import time

from core.jsonio import quarantine, read_json, write_json_atomic

TOOLS = ("brush", "eraser", "line", "rect", "oval")
BACKGROUNDS = {"White": (255, 255, 255), "Cream": (250, 244, 225),
               "Grey": (60, 63, 70), "Black": (0, 0, 0)}
PALETTE = ["#000000", "#FFFFFF", "#E53935", "#FB8C00", "#FDD835", "#43A047",
           "#00ACC1", "#1E88E5", "#8E24AA", "#8D6E63"]
MIN_WIDTH, MAX_WIDTH = 1, 80
MIN_PICTURE = 24                    # a picture can't be resized smaller than this
MAX_PICTURE_SIDE = 2000             # bigger pictures are stored smaller


def pictures_dir(notebook):
    """Where a notebook keeps its own copies of the pictures in it."""
    return os.path.join(os.path.dirname(os.path.abspath(notebook)), "pictures")


def import_picture(source, folder):
    """A copy of `source` in `folder`, the right way up. -> (file name, (width, height)).
    The page never depends on the original, which may move or be deleted."""
    from PIL import Image, ImageOps
    with Image.open(source) as opened:
        img = ImageOps.exif_transpose(opened)
        img.thumbnail((MAX_PICTURE_SIDE, MAX_PICTURE_SIDE))
        clear = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
        img = img.convert("RGBA" if clear else "RGB")
    os.makedirs(folder, exist_ok=True)
    stem, ext, n = time.strftime("pic-%Y%m%d-%H%M%S"), ".png" if clear else ".jpg", 0
    name = stem + ext
    while os.path.exists(os.path.join(folder, name)):
        n += 1
        name = f"{stem}-{n}{ext}"
    img.save(os.path.join(folder, name), **({} if clear else {"quality": 92}))
    return name, img.size


def box(points):
    """(x, y, width, height) of two corners."""
    (x0, y0), (x1, y1) = points
    return min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


class Drawing:
    def __init__(self, size=(800, 600), bg=(255, 255, 255)):
        self.size = size
        self.bg = bg
        self.strokes = []       # {"tool", "color" (rgb or None), "width", "filled", "points"}
        self.redo_list = []
        self.live = None
        self.picture_dir = ""   # set by whoever keeps the pictures; not saved with the page

    # ----- drawing -----
    def begin(self, tool, color, width, filled, point):
        if tool not in TOOLS:
            raise ValueError("unknown tool")
        self.live = {"tool": tool,
                     "color": None if tool == "eraser" else tuple(color),
                     "width": max(MIN_WIDTH, min(MAX_WIDTH, int(width))),
                     "filled": bool(filled) and tool in ("rect", "oval"),
                     "points": [tuple(point)]}
        return self.live

    def last_point(self):
        """Where the last freehand or straight line ended, or None."""
        done = self.visible()
        if done and done[-1]["tool"] in ("brush", "eraser", "line"):
            return done[-1]["points"][-1]
        return None

    def move(self, point, straight=False):
        s = self.live
        if s is None:
            return
        point = tuple(point)
        if s["tool"] in ("brush", "eraser") and not straight:
            if point != s["points"][-1]:
                s["points"].append(point)
        else:                                   # shapes: start point + current end
            s["points"] = [s["points"][0], point]

    # ----- pictures -----
    def add_picture(self, name, size, centre=None):
        """Put a picture in the middle of the page (or at `centre`), at most 80% of it."""
        w, h = self.size
        k = min(1.0, w * 0.8 / size[0], h * 0.8 / size[1])
        pw, ph = size[0] * k, size[1] * k
        cx, cy = centre or (w / 2, h / 2)
        ident = 1 + max((x["id"] for x in self.strokes if x["tool"] == "image"), default=0)
        stroke = {"tool": "image", "id": ident, "file": name,
                  "points": [(cx - pw / 2, cy - ph / 2), (cx + pw / 2, cy + ph / 2)]}
        self.strokes.append(stroke)
        self.redo_list = []
        return ident

    def pictures(self):
        return [x for x in self.visible() if x["tool"] == "image"]

    def picture(self, ident):
        return next((x for x in self.pictures() if x["id"] == ident), None)

    def picture_at(self, point):
        """The id of the topmost picture under `point`, or None."""
        for s in reversed(self.pictures()):
            x, y, w, h = box(s["points"])
            if x <= point[0] <= x + w and y <= point[1] <= y + h:
                return s["id"]
        return None

    def place(self, ident, points):
        """While a picture is dragged; end() keeps it (and undo puts it back)."""
        self.live = {"tool": "place", "id": ident, "points": [tuple(p) for p in points]}

    def remove_picture(self, ident):
        if self.picture(ident) is None:
            return False
        self.strokes.append({"tool": "remove", "id": ident})
        self.redo_list = []
        return True

    def end(self):
        s, self.live = self.live, None
        if s is None:
            return None
        if s["tool"] == "place":
            now = self.picture(s["id"])
            if now is None or now["points"] == s["points"]:
                return None                             # a tap, not a move
        self.strokes.append(s)
        self.redo_list = []
        return s

    def clear(self):
        self.strokes.append({"tool": "clear"})
        self.redo_list = []

    def undo(self):
        if self.strokes:
            self.redo_list.append(self.strokes.pop())
            return True
        return False

    def redo(self):
        if self.redo_list:
            self.strokes.append(self.redo_list.pop())
            return True
        return False

    def visible(self, live=False):
        """What is on the page: the strokes after the last Clear, with every picture where
        it was last put. live: include what the finger is doing right now."""
        last = 0
        for i, s in enumerate(self.strokes):
            if s["tool"] == "clear":
                last = i + 1
        part = self.strokes[last:]
        if live and self.live:
            part = part + [self.live]
        places = {s["id"]: s["points"] for s in part if s["tool"] == "place"}
        gone = {s["id"] for s in part if s["tool"] == "remove"}
        out = []
        for s in part:
            if s["tool"] in ("place", "remove"):
                continue
            if s["tool"] == "image":
                if s["id"] in gone:
                    continue
                if s["id"] in places:
                    s = dict(s, points=places[s["id"]])
            out.append(s)
        return out

    def is_empty(self):
        return not self.visible()

    def set_background(self, bg):
        self.bg = tuple(bg)

    # ----- saving -----
    def to_dict(self):
        strokes = []
        for x in self.strokes:
            x = dict(x)
            if "points" in x:
                x["points"] = [[round(a, 1), round(b, 1)] for a, b in x["points"]]
            strokes.append(x)
        return {"size": list(self.size), "bg": list(self.bg), "strokes": strokes}

    @classmethod
    def from_dict(cls, data):
        """ValueError / KeyError / TypeError when it is not a page."""
        page = cls(size=tuple(int(v) for v in data["size"]), bg=tuple(int(v) for v in data["bg"]))
        for x in data["strokes"]:
            if x["tool"] in ("clear", "remove"):
                page.strokes.append({"tool": x["tool"]} if x["tool"] == "clear"
                                    else {"tool": "remove", "id": int(x["id"])})
                continue
            if x["tool"] in ("image", "place"):
                stroke = {"tool": x["tool"], "id": int(x["id"]),
                          "points": [(float(a), float(b)) for a, b in x["points"]]}
                if len(stroke["points"]) != 2:
                    raise ValueError("not a box")
                if x["tool"] == "image":
                    name = str(x["file"])
                    if os.path.basename(name) != name or name.startswith("."):
                        raise ValueError("not a picture of this notebook")
                    stroke["file"] = name
                page.strokes.append(stroke)
                continue
            if x["tool"] not in TOOLS or not x["points"]:
                raise ValueError("unknown stroke")
            page.strokes.append({
                "tool": x["tool"], "filled": bool(x["filled"]), "width": int(x["width"]),
                "color": None if x["color"] is None else tuple(int(v) for v in x["color"]),
                "points": [(float(a), float(b)) for a, b in x["points"]]})
        return page

    def extent(self):
        """The picture size that leaves nothing out: a page drawn in a bigger window."""
        w, h = self.size
        for x in self.visible():
            for a, b in x["points"]:
                edge = x.get("width", 0) / 2
                w, h = max(w, a + edge), max(h, b + edge)
        return int(w), int(h)

    def render(self):
        """The picture as a Pillow image."""
        from PIL import Image, ImageDraw
        w, h = self.extent()
        img = Image.new("RGB", (w, h), self.bg)
        d = ImageDraw.Draw(img)
        for s in self.visible():
            if s["tool"] == "image":
                _paste(img, s, self.picture_dir)
            else:
                draw_stroke(d, s, self.bg)
        return img

    def save(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.render().save(path)
        return path


def _paste(img, s, folder):
    from PIL import Image, ImageDraw
    x, y, w, h = (int(round(v)) for v in box(s["points"]))
    try:
        with Image.open(os.path.join(folder, s["file"])) as opened:
            pic = opened.convert("RGBA").resize((max(1, w), max(1, h)))
    except OSError:                                     # the copy is gone: leave its frame
        ImageDraw.Draw(img).rectangle((x, y, x + w, y + h), outline=(150, 150, 150), width=2)
        return
    img.paste(pic, (x, y), pic)


def save_pages(path, pages, current):
    write_json_atomic(path, {"v": 1, "current": current,
                             "pages": [p.to_dict() for p in pages]}, indent=None)


def load_pages(path):
    """(pages, the one that was open), or None. A file that can't be used is set aside, not
    written over."""
    data = read_json(path)
    if data is None:
        return None
    try:
        pages = [Drawing.from_dict(p) for p in data["pages"]]
        if not pages:
            return None
        for page in pages:
            page.picture_dir = pictures_dir(path)
        return pages, max(0, min(len(pages) - 1, int(data["current"])))
    except (ValueError, KeyError, TypeError):
        quarantine(path)
        return None


def draw_stroke(d, s, bg):
    col = tuple(bg) if s["color"] is None else tuple(s["color"])
    w = s["width"]
    pts = s["points"]
    r = w / 2
    t = s["tool"]
    if t in ("brush", "eraser", "line"):
        if len(pts) > 1:
            d.line(pts, fill=col, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]):          # round caps (and the dot of a tap)
            d.ellipse((x - r, y - r, x + r, y + r), fill=col)
    elif len(pts) > 1:
        (x0, y0), (x1, y1) = pts
        box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        fill = col if s["filled"] else None
        if t == "rect":
            d.rectangle(box, outline=col, fill=fill, width=w)
        else:
            d.ellipse(box, outline=col, fill=fill, width=w)


def snap_angle(start, end, step=15):
    """`end` turned to the nearest `step` degrees around `start`, keeping the distance."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    a = math.radians(round(math.degrees(math.atan2(dy, dx)) / step) * step)
    r = math.hypot(dx, dy)
    return (start[0] + r * math.cos(a), start[1] + r * math.sin(a))


def square(start, end):
    """The corner that makes the box from `start` to `end` a square."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    side = max(abs(dx), abs(dy))
    return (start[0] + math.copysign(side, dx), start[1] + math.copysign(side, dy))


# ---- zoom / pan (the view onto the picture; the picture itself never changes) ---------
MIN_ZOOM, MAX_ZOOM, ZOOM_STEP = 1.0, 8.0, 1.5


def clamp_zoom(z):
    return max(MIN_ZOOM, min(MAX_ZOOM, float(z)))


def clamp_pan(pan, size, zoom):
    """Keep the zoomed picture covering the panel. `pan` is the picture's top-left
    offset in panel pixels (y measured down): between size*(1-zoom) and 0."""
    return tuple(min(0.0, max(s * (1 - zoom), p)) for p, s in zip(pan, size))


def zoom_about(pan, size, zoom, new_zoom, centre=None):
    """New (pan, zoom) after zooming so the point `centre` (panel pixels, y down;
    default the middle) stays under the finger."""
    new_zoom = clamp_zoom(new_zoom)
    cx, cy = centre if centre is not None else (size[0] / 2, size[1] / 2)
    k = new_zoom / zoom
    pan = (cx - (cx - pan[0]) * k, cy - (cy - pan[1]) * k)
    return clamp_pan(pan, size, new_zoom), new_zoom
