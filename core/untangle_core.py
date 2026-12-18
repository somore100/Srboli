# core/untangle_core.py - "Untangle": a closed loop of points dropped in a mess; move them
# until no line crosses another, so the loop opens into one ring. Kivy-free.
# Points are (x, y) in 0..1; line i joins point i to point i + 1 (the last to the first).
import math
import random

LEVELS = [("Easy", 8), ("Normal", 14), ("Hard", 22), ("Huge", 30)]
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


def crossings(points):
    """The set of line numbers that cross another line, and how many crossings there are."""
    n, bad, count = len(points), set(), 0
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue                             # neighbours share a point
            if segments_cross(points[i], points[(i + 1) % n], points[j], points[(j + 1) % n]):
                bad.update((i, j))
                count += 1
    return bad, count


def new_game(n, rng=None):
    """n points well apart, with plenty of crossings. A closed loop can always be untangled."""
    rng = rng or random.Random()
    gap = 0.6 / math.sqrt(n)
    best = None
    for _ in range(40):
        pts = []
        tries = 0
        while len(pts) < n:
            p = (rng.uniform(MARGIN, 1 - MARGIN), rng.uniform(MARGIN, 1 - MARGIN))
            tries += 1
            if tries > 2000:
                gap *= 0.8
                tries = 0
            if all(math.dist(p, q) >= gap for q in pts):
                pts.append(p)
        count = crossings(pts)[1]
        if best is None or count > best[0]:
            best = (count, pts)
        if count >= n:
            return pts
    return best[1]


def roundness(points):
    """0..100: how close the loop is to a circle (area against its length). Only means
    something once nothing crosses; a tangled loop scores 0."""
    if crossings(points)[1]:
        return 0
    n = len(points)
    area = abs(sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1]
                   for i in range(n))) / 2
    length = sum(math.dist(points[i], points[(i + 1) % n]) for i in range(n))
    if not length:
        return 0
    # a regular n-gon is the best n points can do, so it scores 100
    best = math.pi / (n * math.tan(math.pi / n))
    return min(100, round(100 * (4 * math.pi * area / length ** 2) / best))


def clamp(p):
    return (min(1 - MARGIN / 2, max(MARGIN / 2, p[0])), min(1 - MARGIN / 2, max(MARGIN / 2, p[1])))


def nearest_point(points, p, reach, scale=(1.0, 1.0)):
    """The point within `reach` of p (distances measured after `scale`, i.e. in pixels)."""
    def d(q):
        return math.hypot((q[0] - p[0]) * scale[0], (q[1] - p[1]) * scale[1])
    i = min(range(len(points)), key=lambda k: d(points[k]))
    return i if d(points[i]) <= reach else None


def nearest_place(points, p, reach, scale=(1.0, 1.0)):
    """(line number, 0..1 along it) of the rope's place closest to p, or None."""
    n, best = len(points), None
    px, py = p[0] * scale[0], p[1] * scale[1]
    for i in range(n):
        ax, ay = points[i][0] * scale[0], points[i][1] * scale[1]
        bx, by = points[(i + 1) % n][0] * scale[0], points[(i + 1) % n][1] * scale[1]
        dx, dy = bx - ax, by - ay
        t = 0.0 if not (dx or dy) else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        dist = math.hypot(ax + dx * t - px, ay + dy * t - py)
        if dist <= reach and (best is None or dist < best[0]):
            best = (dist, i, t)
    return None if best is None else (best[1], best[2])


def pull_weights(n, line, t):
    """{point: how much it follows} when the rope is grabbed at `line`, `t` along it."""
    out = {}
    for start, step, share in ((line, -1, 1 - t), ((line + 1) % n, 1, t)):
        for k, f in enumerate(FOLLOW):
            i = (start + step * k) % n
            # the nearer end of the grabbed line follows almost fully
            w = f * (0.5 + 0.5 * share if k == 0 else (0.3 + 0.7 * share))
            out[i] = max(out.get(i, 0.0), min(1.0, w))
    near = line if t < 0.5 else (line + 1) % n
    out[near] = 1.0
    return out


def moved(points, weights, dx, dy):
    """A new list with each weighted point shifted by its share of (dx, dy)."""
    out = list(points)
    for i, w in weights.items():
        out[i] = clamp((points[i][0] + dx * w, points[i][1] + dy * w))
    return out
