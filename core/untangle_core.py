# core/untangle_core.py - "Untangle": points and lines dropped in a mess; move the points
# until no line crosses another. Two kinds: a closed loop (which opens into one ring) and a
# net (points with several lines each). Kivy-free. Points are (x, y) in 0..1; lines are
# (point, point) pairs.
# SPDX-FileCopyrightText: 2026-2027 somore100 <https://github.com/somore100/Srboli>
# SPDX-License-Identifier: LicenseRef-Apache-2.0-with-Commons-Clause
import math
import random

LEVELS = [("Easy", 8), ("Normal", 14), ("Hard", 22), ("Huge", 30)]
NET_LEVELS = [("Easy", 6), ("Normal", 10), ("Hard", 15), ("Huge", 22)]
MARGIN = 0.05
# pulling a rope: how much the neighbours of the grabbed place follow, by distance along it
FOLLOW = (1.0, 0.6, 0.3, 0.12)


def _side(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def segments_cross(a, b, c, d):
    """True when the lines a-b and c-d cross or one touches the other's inside."""
    d1, d2, d3, d4 = _side(c, d, a), _side(c, d, b), _side(a, b, c), _side(a, b, d)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return True

    def on(p, q, r):                                 # r lies on p-q, given collinear
        return (min(p[0], q[0]) <= r[0] <= max(p[0], q[0]) and min(p[1], q[1]) <= r[1] <= max(p[1], q[1]))
    eps = 1e-12
    return ((abs(d1) < eps and on(c, d, a)) or (abs(d2) < eps and on(c, d, b))
            or (abs(d3) < eps and on(a, b, c)) or (abs(d4) < eps and on(a, b, d)))


def ring(n):
    """The lines of a closed loop of n points."""
    return [(i, (i + 1) % n) for i in range(n)]


def _overlay(points, e, f):
    """True when lines e and f cross, or lie on top of each other."""
    shared = set(e) & set(f)
    if not shared:
        return segments_cross(points[e[0]], points[e[1]], points[f[0]], points[f[1]])
    # they meet in a point: a problem only if they leave it in (nearly) the same direction
    o = points[shared.pop()]
    a, b = (points[i] for i in (e[0], e[1], f[0], f[1]) if points[i] != o) if (
        sum(points[i] != o for i in (*e, *f)) == 2) else (o, o)
    ax, ay, bx, by = a[0] - o[0], a[1] - o[1], b[0] - o[0], b[1] - o[1]
    length = math.hypot(ax, ay) * math.hypot(bx, by)
    return bool(length) and ax * bx + ay * by > 0 and abs(ax * by - ay * bx) / length < 0.015


def crossings(points, edges=None):
    """The set of line numbers that cross another line, and how many crossings there are."""
    edges = ring(len(points)) if edges is None else edges
    bad, count = set(), 0
    for i in range(len(edges)):
        for j in range(i + 1, len(edges)):
            if _overlay(points, edges[i], edges[j]):
                bad.update((i, j))
                count += 1
    return bad, count


def _spread(n, rng):
    """n points well apart."""
    gap, pts, tries = 0.6 / math.sqrt(n), [], 0
    while len(pts) < n:
        p = (rng.uniform(MARGIN, 1 - MARGIN), rng.uniform(MARGIN, 1 - MARGIN))
        tries += 1
        if tries > 2000:
            gap, tries = gap * 0.8, 0
        if all(math.dist(p, q) >= gap for q in pts):
            pts.append(p)
    return pts


def _planar_lines(points, rng):
    """Lines between `points` that do not cross: every point gets at least two."""
    n, full = len(points), []
    for e in sorted(((i, j) for i in range(n) for j in range(i + 1, n)),
                    key=lambda e: math.dist(points[e[0]], points[e[1]])):
        if not any(_overlay(points, e, f) for f in full):
            full.append(e)
    # thin it out, so there is room to move: drop random lines down to about 1.7 per point
    lines = list(full)
    for e in rng.sample(full, len(full)):
        if len(lines) <= round(1.7 * n):
            break
        if all(sum(k in f for f in lines) > 2 for k in e) and _joined(n, [f for f in lines if f != e]):
            lines.remove(e)
    return lines


def _joined(n, lines):
    seen, todo = {0}, [0]
    while todo:
        k = todo.pop()
        for a, b in lines:
            for x, y in ((a, b), (b, a)):
                if x == k and y not in seen:
                    seen.add(y)
                    todo.append(y)
    return len(seen) == n


def new_net(n, rng=None):
    """(tangled points, lines, a solution) for a net that can be laid out with no crossings."""
    rng = rng or random.Random()
    solution = _spread(n, rng)
    lines = _planar_lines(solution, rng)
    best = None
    for _ in range(40):
        pts = _spread(n, rng)
        count = crossings(pts, lines)[1]
        if best is None or count > best[0]:
            best = (count, pts)
        if count >= n:
            break
    return best[1], lines, solution


def new_game(n, rng=None):
    """n points well apart, with plenty of crossings. A closed loop can always be untangled."""
    rng = rng or random.Random()
    best = None
    for _ in range(40):
        pts = _spread(n, rng)
        count = crossings(pts)[1]
        if best is None or count > best[0]:
            best = (count, pts)
        if count >= n:
            break
    return best[1]


def circle_for(points, scale=(1.0, 1.0)):
    """The loop laid out as a circle (round on a screen of size `scale`), turned and
    directed so the points travel least."""
    n = len(points)
    r = 0.4 * min(scale)
    rx, ry = r / scale[0], r / scale[1]
    options = []
    for way in (1, -1):
        for k in range(n * 4):
            turn = k * math.pi / (n * 2)
            options.append([(0.5 + rx * math.cos(turn + way * i * 2 * math.pi / n),
                             0.5 + ry * math.sin(turn + way * i * 2 * math.pi / n)) for i in range(n)])
    return min(options, key=lambda o: sum(math.dist(a, b) for a, b in zip(points, o)))


def roundness(points, scale=(1.0, 1.0)):
    """0..100: how close the loop is to a circle (area against its length). Only means
    something once nothing crosses; a tangled loop scores 0."""
    if crossings(points)[1]:
        return 0
    points = [(x * scale[0], y * scale[1]) for x, y in points]   # as seen on the screen
    n = len(points)
    area = abs(sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
                   for i in range(n))) / 2
    length = sum(math.dist(points[i], points[(i + 1) % n]) for i in range(n))
    if not length:
        return 0
    # a regular n-gon is the best n points can do, so it scores 100
    best = math.pi / (n * math.tan(math.pi / n))
    return min(100, round(100 * (4 * math.pi * area / length ** 2) / best))


def even_points(points, scale=(1.0, 1.0)):
    """The points of an untangled loop that already sit like part of an even circle: at the
    circle's distance from the middle, with both neighbours at an even spacing."""
    if crossings(points)[1]:
        return set()
    n = len(points)
    px = [(x * scale[0], y * scale[1]) for x, y in points]
    mid = (sum(x for x, _ in px) / n, sum(y for _, y in px) / n)
    radius = sum(math.dist(mid, p) for p in px) / n
    step = 2 * radius * math.sin(math.pi / n)
    if not step:
        return set()
    return {i for i in range(n) if abs(math.dist(mid, px[i]) - radius) <= 0.12 * radius
            and all(abs(math.dist(px[i], px[j % n]) - step) <= 0.35 * step for j in (i - 1, i + 1))}


def clamp(p):
    return (min(1 - MARGIN / 2, max(MARGIN / 2, p[0])), min(1 - MARGIN / 2, max(MARGIN / 2, p[1])))


def nearest_point(points, p, reach, scale=(1.0, 1.0)):
    """The point within `reach` of p (distances measured after `scale`, i.e. in pixels)."""
    def d(q):
        return math.hypot((q[0] - p[0]) * scale[0], (q[1] - p[1]) * scale[1])
    i = min(range(len(points)), key=lambda k: d(points[k]))
    return i if d(points[i]) <= reach else None


def nearest_place(points, p, reach, scale=(1.0, 1.0), edges=None):
    """(line number, 0..1 along it) of the rope's place closest to p, or None."""
    edges = ring(len(points)) if edges is None else edges
    best = None
    px, py = p[0] * scale[0], p[1] * scale[1]
    for i, (u, v) in enumerate(edges):
        ax, ay = points[u][0] * scale[0], points[u][1] * scale[1]
        bx, by = points[v][0] * scale[0], points[v][1] * scale[1]
        dx, dy = bx - ax, by - ay
        t = 0.0 if not (dx or dy) else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        dist = math.hypot(ax + dx * t - px, ay + dy * t - py)
        if dist <= reach and (best is None or dist < best[0]):
            best = (dist, i, t)
    return None if best is None else (best[1], best[2])


def pull_weights(n, line, t, edges=None):
    """{point: how much it follows} when the rope is grabbed at `line`, `t` along it."""
    follow = FOLLOW if edges is None else FOLLOW[:3]  # a net has more neighbours per step
    edges = ring(n) if edges is None else edges
    ends = edges[line]
    out = {}
    for end, share in zip(ends, (1 - t, t)):
        seen, layer = set(ends), [end]
        for k, f in enumerate(follow):
            # the nearer end of the grabbed line follows almost fully
            w = f * (0.5 + 0.5 * share if k == 0 else (0.3 + 0.7 * share))
            for i in layer:
                out[i] = max(out.get(i, 0.0), min(1.0, w))
            step = []
            for a, b in edges:
                for x, y in ((a, b), (b, a)):
                    if x in layer and y not in seen:
                        seen.add(y)
                        step.append(y)
            layer = step
    out[ends[0] if t < 0.5 else ends[1]] = 1.0
    return out


def moved(points, weights, dx, dy):
    """A new list with each weighted point shifted by its share of (dx, dy)."""
    out = list(points)
    for i, w in weights.items():
        out[i] = clamp((points[i][0] + dx * w, points[i][1] + dy * w))
    return out
