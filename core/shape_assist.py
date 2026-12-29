# core/shape_assist.py - tidy what a mouse or finger drew: smooth a line, or turn a rough
# line, arrow, box, circle, triangle or diamond into a clean one. No Kivy.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math

MIN_SIZE = 24           # smaller than this is writing, not a shape (picture pixels)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _length(points):
    return sum(_dist(a, b) for a, b in zip(points, points[1:]))


def _to_segment(p, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    if not dx and not dy:
        return _dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return _dist(p, (ax + t * dx, ay + t * dy))


def smooth(points, passes=2):
    """The shake taken out; both ends stay exactly where they were."""
    pts = [tuple(p) for p in points]
    for _ in range(passes):
        if len(pts) < 3:
            break
        pts = [pts[0]] + [((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4)
                          for a, b, c in zip(pts, pts[1:], pts[2:])] + [pts[-1]]
    return pts


def simplify(points, tolerance):
    """Ramer-Douglas-Peucker: the few points that carry the shape."""
    if len(points) < 3:
        return list(points)
    a, b = points[0], points[-1]
    worst, at = max((_to_segment(p, a, b), i) for i, p in enumerate(points[1:-1], 1))
    if worst <= tolerance:
        return [a, b]
    return simplify(points[:at + 1], tolerance)[:-1] + simplify(points[at:], tolerance)


def _even(points, count=64):
    """`count` points evenly along the line, so slow parts don't weigh more."""
    total = _length(points)
    if not total:
        return list(points)
    step, out, walked, want = total / (count - 1), [points[0]], 0.0, total / (count - 1)
    for a, b in zip(points, points[1:]):
        seg = _dist(a, b)
        while seg and walked + seg >= want and len(out) < count:
            t = (want - walked) / seg
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            want += step
        walked += seg
    return out


def _level(a, b, within=6):
    """b moved so the line is flat, upright or at 45 degrees, when it nearly is."""
    angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    near = round(angle / 45) * 45
    if abs(angle - near) > within:
        return b
    r = _dist(a, b)
    return (a[0] + r * math.cos(math.radians(near)), a[1] + r * math.sin(math.radians(near)))


def _arrow(points, size):
    """A shaft drawn first and then its head, in one stroke."""
    start = points[0]
    far = max(_dist(start, p) for p in points)
    # the first time the tip is reached: drawing the head comes back to it
    tip_at = next(i for i, p in enumerate(points) if _dist(start, p) >= far * 0.95)
    tip, head = points[tip_at], points[tip_at:]
    if far < size * 0.6 or _length(head) < far * 0.2 or tip_at < 2:
        return None
    if any(_to_segment(p, start, tip) > far * 0.07 for p in points[:tip_at]):
        return None                                         # the shaft is not straight
    reach = max(_dist(tip, p) for p in head)
    if not far * 0.08 <= reach <= far * 0.45:
        return None
    tip = _level(start, tip)
    angle = math.atan2(tip[1] - start[1], tip[0] - start[0])
    barb = max(12.0, min(reach, far * 0.3))
    wings = [(tip[0] - barb * math.cos(angle + s), tip[1] - barb * math.sin(angle + s))
             for s in (0.5, -0.5)]
    return {"tool": "brush", "kind": "arrow", "points": [start, tip, wings[0], tip, wings[1]]}


def _corners(loop, size):
    """The corners of a closed outline."""
    far = max(range(len(loop)), key=lambda i: _dist(loop[0], loop[i]))
    if far in (0, len(loop) - 1):
        return []
    tolerance = size * 0.06
    found = simplify(loop[:far + 1], tolerance)[:-1] + simplify(loop[far:], tolerance)[:-1]
    changed = True
    while changed and len(found) > 3:            # drop points in the middle of a side
        changed = False
        for i, p in enumerate(found):
            if _to_segment(p, found[i - 1], found[(i + 1) % len(found)]) <= tolerance:
                del found[i]
                changed = True
                break
    return found


def _miss(points, corners):
    """How far the drawing strays from a polygon, on average."""
    sides = list(zip(corners, corners[1:] + corners[:1]))
    return sum(min(_to_segment(p, a, b) for a, b in sides) for p in points) / len(points)


def recognise(points):
    """{"tool", "kind", "points"} of the clean shape a rough stroke meant, or None."""
    if len(points) < 4:
        return None
    pts = _even([tuple(p) for p in points])
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = x1 - x0, y1 - y0
    size = math.hypot(w, h)
    if size < MIN_SIZE:
        return None
    start, end, length = pts[0], pts[-1], _length(pts)
    chord = _dist(start, end)
    if chord and length < chord * 1.15 and max(_to_segment(p, start, end) for p in pts) < chord * 0.07:
        return {"tool": "line", "kind": "line", "points": [start, _level(start, end)]}
    closed = chord < min(length * 0.18, size * 0.35)
    if not closed:
        return _arrow(pts, size)
    if min(w, h) < MIN_SIZE / 2:
        return None

    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, w / 2, h / 2
    box_miss = _miss(pts, box)
    oval_miss = sum(abs(math.hypot((x - cx) / a, (y - cy) / b) - 1) for x, y in pts) \
        / len(pts) * math.sqrt(a * b)
    corners = _corners(pts + [start], size)
    poly_miss = _miss(pts, corners) if len(corners) in (3, 4) else float("inf")
    limit = size * 0.045

    if box_miss < limit and box_miss <= oval_miss:
        return {"tool": "rect", "kind": "box", "points": [(x0, y0), (x1, y1)]}
    if poly_miss < limit and poly_miss < oval_miss * 0.7:
        kind = "triangle" if len(corners) == 3 else "four-sided shape"
        return {"tool": "brush", "kind": kind, "points": corners + [corners[0]]}
    if oval_miss < limit:
        kind = "oval"
        if abs(w - h) < 0.15 * max(w, h):
            kind, r = "circle", (w + h) / 4
            x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
        return {"tool": "oval", "kind": kind, "points": [(x0, y0), (x1, y1)]}
    return None
