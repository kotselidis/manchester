"""Gives every house exact straight walls and even roofs: src/main/resources/data/shapes.gz. Until here a house was one height for each square meter, and that makes ragged edges.
The outlines of today come from OpenStreetMap, those of the past from the old plans. The roofs are the flat, sloping or pointed surfaces that fit the laser heights best.
Run it after streets.py, century.py and houses.py, with the same folder.

The file has how many roofs there are, how many walls in each of the 9 layers (today, gone since 2002, newer than 2020, 1650, 1809, 1850, 1889, 1955, and the three places of around.py side by side), then for each layer the roof
in the middle of each square meter, 0 for none, as the difference to the one before, the roofs, the walls, and which roofs are on both sides of each wall. City.java tells what is in them."""
import gzip, json, math, multiprocessing, os
import numpy as np, shapely
from PIL import Image
from rasterio import features
from scipy import ndimage as nd
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
import around, century as c, houses, prepare as p

N, OUT = p.N, p.OUT
CAP = 3.2  # a guess: how high the roofs of old houses are, as before
MIDDLE = (0.513, 0.507)  # the point of a cell whose roof is noted
rng = np.random.default_rng(1889)


def picture(name):
    return np.asarray(Image.open(f'{OUT}/{name}.png'))


def polygons(g):
    return [q for q in getattr(g, 'geoms', [g]) if isinstance(q, Polygon) and q.area > 0.5]


def axis(poly):
    """@return the direction that most of the walls have, in radians from 0 to 90 degrees"""
    x = np.array(poly.exterior.coords)
    d = np.diff(x, axis=0)
    long = np.hypot(*d.T)
    turn = 4 * np.arctan2(d[:, 1], d[:, 0])
    return math.atan2((long ** 1.5 * np.sin(turn)).sum(), (long ** 1.5 * np.cos(turn)).sum()) / 4


def cells(poly):
    """@return the middles of the square meters inside"""
    x0, y0, x1, y1 = poly.bounds
    x, y = np.meshgrid(np.arange(math.floor(x0), math.ceil(x1)) + 0.5, np.arange(math.floor(y0), math.ceil(y1)) + 0.5)
    x, y = x.ravel(), y.ravel()
    inside = shapely.contains_xy(poly, x, y) & (x > 0) & (y > 0) & (x < N) & (y < N)
    return x[inside], y[inside]


def rest(m):
    """@param m sums of 1, u, v, h, uu, uv, vv, uh, vh, hh in the last axis @return the squared distance of the heights from the best plane"""
    n, u, v, h, uu, uv, vv, uh, vh, hh = np.moveaxis(m, -1, 0)
    n = np.maximum(n, 1e-9)
    a, b, d, e, f, g = uu - u * u / n + 0.5, uv - u * v / n, vv - v * v / n + 0.5, uh - u * h / n, vh - v * h / n, hh - h * h / n
    det = a * d - b * b
    x, y = (e * d - f * b) / det, (f * a - e * b) / det
    return np.maximum(0, g - x * e - y * f)


def moments(u, v, h):
    return np.stack([np.ones_like(u), u, v, h, u * u, u * v, v * v, u * h, v * h, h * h], -1)


def divide(u, v, m, bounds, deep=0):
    """@return the rectangles u0, v0, u1, v1 that each have an even roof"""
    all_ = rest(m.sum(0))
    best = (max(26, 0.05 * all_), None)
    if deep < 7 and len(u) > 14:
        for k, t in enumerate((u, v)):
            low = math.floor(t.min())
            bins = np.floor(t - low).astype(int)
            n = bins.max() + 1
            if n < 6:
                continue
            sums = np.zeros((n, 10))
            np.add.at(sums, bins, m)
            left = np.cumsum(sums, 0)[:-1]
            gain = all_ - rest(left) - rest(left[-1] + sums[-1] - left)
            few = np.minimum(left[:, 0], len(u) - left[:, 0]) < 7
            gain[few] = 0
            gain[:2] = gain[-2:] = 0
            i = int(gain.argmax())
            if gain[i] > best[0]:
                best = (gain[i], (k, low + i + 1.0))
    if best[1] is None or (10 < len(u) < 320 and spire(u, v, m[:, 3], 1.4 * (all_ - best[0]))):
        return [bounds]
    k, at = best[1]
    is_ = (u if k == 0 else v) < at
    one, two = list(bounds), list(bounds)
    one[2 + k] = two[k] = at
    return divide(u[is_], v[is_], m[is_], tuple(one), deep + 1) + divide(u[~is_], v[~is_], m[~is_], tuple(two), deep + 1)


def spire(u, v, h, plane):
    """@return the top, how steep it is and the middle, if a roof falls to all sides from a point; how well a plane fits is known already"""
    if np.ptp(h) < 4:
        return None
    best, order = None, np.argsort(-h)[:12]
    for a, b in [(u[order].mean(), v[order].mean()), ((u.min() + u.max()) / 2, (v.min() + v.max()) / 2), (u[order[0]], v[order[0]])]:
        far = np.maximum(abs(u - a), abs(v - b))
        (top, steep), *_ = np.linalg.lstsq(np.stack([np.ones_like(far), -far], 1), h, rcond=None)
        error = ((h - top + steep * far) ** 2).sum()
        if steep > 0.9 and error < min(0.35 * plane, 6 * len(h)) and (best is None or error < best[0]):
            best = (error, float(min(top, h.max() + 2)), float(min(steep, 9)), float(a), float(b))
    return best


def roof(poly, turn, high):
    """@return the surface that fits best: height in the middle, two slopes, the middle, and how steep it is to all four sides"""
    inner = poly.buffer(-0.7)
    x, y = cells(inner if inner.area > 5 else poly)
    mid = poly.representative_point() if not poly.contains(poly.centroid) else poly.centroid
    if len(x) == 0:
        x, y = np.array([mid.x]), np.array([mid.y])
    h = high[np.clip(y.astype(int), 0, N - 1), np.clip(x.astype(int), 0, N - 1)]
    level = float(np.median(h))
    keep = abs(h - level) < 12
    if poly.area > 320 or len(h) < 11:
        x, y, h = x[keep], y[keep], h[keep]
    flat = (level, 0, 0, mid.x, mid.y, 0)
    if len(h) < 11:
        return flat
    du, dv = (x - mid.x) * math.cos(turn) + (y - mid.y) * math.sin(turn), (y - mid.y) * math.cos(turn) - (x - mid.x) * math.sin(turn)
    error = ((h - h.mean()) ** 2).sum()
    if error < 0.12 * len(h):
        return flat
    (a, b, d), *_ = np.linalg.lstsq(np.stack([np.ones_like(du), du, dv], 1), h, rcond=None)
    b, d = (0 if abs(b) < 0.35 * abs(d) else b), (0 if abs(d) < 0.35 * abs(b) else d)
    a = float(np.median(h - b * du - d * dv))
    plane = ((h - a - b * du - d * dv) ** 2).sum()
    if len(h) < 320:
        top = spire(du, dv, h, min(plane, error))
        if top:
            return (top[1], 0, 0, mid.x + top[3] * math.cos(turn) - top[4] * math.sin(turn), mid.y + top[3] * math.sin(turn) + top[4] * math.cos(turn), top[2])
    peak, half = int(h.argmax()), max(abs(du).max(), abs(dv).max()) + 0.7
    if len(h) < 200 and h[peak] - np.percentile(h, 25) > 5 and max(abs(du[peak]), abs(dv[peak])) < 0.4 * half:  # a tower with a small point, or a dome
        return (float(h[peak]), 0, 0, mid.x, mid.y, float((h[peak] - np.percentile(h, 25)) / half))
    if plane > 0.5 * error or math.hypot(b, d) < 0.09 or math.hypot(b, d) > 1.7:
        return flat
    out = (a, b * math.cos(turn) - d * math.sin(turn), b * math.sin(turn) + d * math.cos(turn), mid.x, mid.y, 0)
    corners = tall(out, *np.array(poly.exterior.coords).T, turn)
    if corners.max() > np.percentile(h, 97) + 2.5 or corners.min() < np.percentile(h, 3) - 3:  # it would stick out
        return flat
    return out


def tall(r, x, y, turn):
    dx, dy = x - r[3], y - r[4]
    far = np.maximum(abs(dx * math.cos(turn) + dy * math.sin(turn)), abs(dy * math.cos(turn) - dx * math.sin(turn)))
    return np.maximum(0, r[0] + r[1] * dx + r[2] * dy - r[5] * far)


def tidy(parts):
    """Gives small slivers to the neighbor with the longest common wall."""
    parts = [q for q in parts if q.area > 0.05] or parts
    while len(parts) > 1:
        i = min(range(len(parts)), key=lambda k: parts[k].area if parts[k].buffer(-0.9).is_empty is False else parts[k].area / 50)
        thin = parts[i].buffer(-0.9).is_empty
        if parts[i].area > 9 and not thin:
            break
        shared = [(parts[i].boundary.intersection(q.boundary).length if k != i else -1) for k, q in enumerate(parts)]
        k = int(np.argmax(shared))
        if shared[k] <= 0.1:
            break
        one = polygons(unary_union([parts[i], parts[k]]))
        if len(one) != 1:
            break
        parts = [q for j, q in enumerate(parts) if j not in (i, k)] + one
    return parts


def circle(poly):
    """@return the round part of a house, or None"""
    x = np.array(poly.exterior.coords)[:-1]
    if len(x) < 14 or poly.area < 200:
        return None
    line, best = poly.exterior, (0, None)
    points = np.array([line.interpolate(d).coords[0] for d in np.arange(0, line.length, 1.)])
    for _ in range(300):
        a, b, d = x[rng.choice(len(x), 3, replace=False)]
        m = 2 * np.array([b - a, d - a])
        if abs(np.linalg.det(m)) < 1:
            continue
        mid = np.linalg.solve(m, [b @ b - a @ a, d @ d - a @ a])
        r = np.hypot(*(a - mid))
        on = (abs(np.hypot(*(points - mid).T) - r) < 0.45).sum() / (2 * math.pi * r)
        if 7 < r < 60 and on > max(best[0], 0.55):
            best = (on, Point(*mid).buffer(r + 0.4, 48))
    return best[1]


def rings(poly, high, disc):
    """A round house: its roof goes up or down in circles."""
    mid, r = disc.centroid, math.sqrt(disc.area / math.pi)
    x, y = cells(poly)
    far, h = np.hypot(x - mid.x, y - mid.y), high[y.astype(int), x.astype(int)]
    levels = [np.median(h[(far >= a) & (far < a + 1)]) if ((far >= a) & (far < a + 1)).any() else np.nan for a in range(int(r))]
    out, a = [], len(levels)
    cuts = []
    while a > 3:  # from outside in, a new ring where the roof is a meter higher or lower
        b = a - 1
        while b > 0 and abs(np.nanmedian(levels[max(0, b - 1):b + 1]) - np.nanmedian(levels[b:a])) < 1.8:
            b -= 1
        if b <= 1:
            break
        if a - b >= 1:
            cuts.append(b)
        a = b
    parts, left = [], poly
    for a in cuts:
        inner = Point(mid.x, mid.y).buffer(a, 24)
        parts += polygons(left.difference(inner))
        left = left.intersection(inner)
    return [(q, (float(np.median(high[tuple(c_.astype(int) for c_ in cells(q)[::-1])])) if len(cells(q)[0]) else float(np.nanmedian(levels)), 0, 0, mid.x, mid.y, 0)) for q in parts + polygons(left)]


def house(poly, high):
    """@return the parts of a house of today, each with its roof"""
    turn = axis(poly)
    disc = circle(poly)
    if disc:
        out = [(q, r, turn) for q, r in rings(poly.intersection(disc), high, disc)]
        for q in polygons(poly.difference(disc)):
            if q.buffer(-0.8).is_empty:
                k = max(range(len(out)), key=lambda i: out[i][0].boundary.intersection(q.boundary.buffer(0.01)).length)
                one = polygons(unary_union([out[k][0], q.buffer(0.001)]))
                out[k] = (max(one, key=lambda g: g.area), *out[k][1:])
            else:
                out += house(q, high)
        return out
    inner = poly.buffer(-0.7)
    x, y = cells(inner if inner.area > 0.4 * poly.area else poly)
    if len(x) < 25:
        parts = [poly]
    else:
        h = high[y.astype(int), x.astype(int)]
        ox, oy = poly.centroid.x, poly.centroid.y
        u, v = (x - ox) * math.cos(turn) + (y - oy) * math.sin(turn), (y - oy) * math.cos(turn) - (x - ox) * math.sin(turn)
        boxes = divide(u, v, moments(u, v, h), (-999, -999, 999, 999))
        parts = [poly]
        if len(boxes) > 1:
            parts = []
            for b in boxes:
                piece = affinity.translate(affinity.rotate(box(*b), turn, origin=(0, 0), use_radians=True), ox, oy)
                parts += polygons(poly.intersection(piece))
            parts = tidy(parts)
    out = [[q, roof(q, turn, high)] for q in parts]
    out = [o for o in out if o[1]]
    # parts beside each other with the same flat roof are one
    again = True
    while again:
        again = False
        for i in range(len(out)):
            for k in range(i):
                a, b = out[i], out[k]
                if not any(a[1][j] or b[1][j] for j in (1, 2, 5)) and abs(a[1][0] - b[1][0]) < 0.7 and a[0].boundary.intersection(b[0].boundary).length > 1:
                    one = polygons(unary_union([a[0], b[0]]))
                    if len(one) == 1:
                        level = (a[1][0] * a[0].area + b[1][0] * b[0].area) / (a[0].area + b[0].area)
                        mid = one[0].representative_point()
                        out = [o for j, o in enumerate(out) if j not in (i, k)] + [[one[0], (level, 0, 0, mid.x, mid.y, 0)]]
                        again = True
                        break
            if again:
                break
    return [(q, r, turn) for q, r in out]


def plots(poly):
    """Cuts a block of an old plan into houses, straight across. Where one house ended is a guess."""
    turn = axis(poly)
    todo, out = [affinity.rotate(poly, -turn, origin=(0, 0), use_radians=True)], []
    while todo:
        q = todo.pop()
        x0, y0, x1, y1 = q.bounds
        w, h = x1 - x0, y1 - y0
        if max(w, h) < rng.uniform(9, 17) or q.area < 60:
            out.append(affinity.rotate(q, turn, origin=(0, 0), use_radians=True))
            continue
        at = rng.uniform(0.42, 0.58)
        cut = box(x0 - 1, y0 - 1, x0 + at * w, y1 + 1) if w > h else box(x0 - 1, y0 - 1, x1 + 1, y0 + at * h)
        two = polygons(q.intersection(cut)) + polygons(q.difference(cut))
        if len(two) < 2:
            out.append(affinity.rotate(q, turn, origin=(0, 0), use_radians=True))
        else:
            todo += two
    return [(q, turn) for q in (tidy(out) if len(out) < 60 else out)]


def apart(polys):
    """Houses that overlap on the map: the smaller one keeps the place."""
    polys = sorted((shapely.make_valid(q) for q in polys), key=lambda q: q.area)
    tree, out = shapely.STRtree(polys), []
    for i, q in enumerate(polys):
        over = [polys[k] for k in tree.query(q, predicate='intersects') if k < i]
        if over:
            q = q.difference(unary_union(over))
        out += [(k, i) for k in polygons(q) if k.area > 4 and not k.buffer(-0.4).is_empty]
    return [k for k, _ in out]


def runs(poly):
    """@return the walls of a house from corner to corner, also around a soft bend: points, and the meters until each of them"""
    out = []
    for ring in (poly.exterior, *poly.interiors):
        x = np.array(ring.coords)[:-1]
        d = np.roll(x, -1, 0) - x
        way = np.arctan2(d[:, 1], d[:, 0])
        bend = np.abs((way - np.roll(way, 1) + math.pi) % (2 * math.pi) - math.pi) > math.radians(26)
        n = len(x)
        starts = np.nonzero(bend)[0]
        if len(starts) == 0:
            starts = np.array([0])
        for i, a in enumerate(starts):
            b = starts[(i + 1) % len(starts)]
            many = (b - a) % n or n
            points = x[[(a + k) % n for k in range(many + 1)]]
            out.append((points, np.concatenate([[0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])))
    return out


def layer(parts, houses, first_roof):
    """@param parts polygon, roof and direction of each part @param houses whole houses, for long walls that go on over several parts @return the roof in the middle of each square meter, the walls, and the roofs beside them"""
    shapes = np.array([q for q, *_ in parts])
    tree = shapely.STRtree(shapes)
    lines = unary_union([LineString(r.coords) for q in shapes for r in (q.exterior, *q.interiors)])
    a, b = [], []
    for g in getattr(lines, 'geoms', [lines]):
        x = np.array(g.coords)
        a.append(x[:-1])
        b.append(x[1:])
    a, b = np.concatenate(a), np.concatenate(b)
    long = np.hypot(*(b - a).T)
    a, b, long = a[long > 1e-3], b[long > 1e-3], long[long > 1e-3]
    mid, side = (a + b) / 2, np.stack([-(b - a)[:, 1], (b - a)[:, 0]], 1) / long[:, None]

    def there(points):
        out = np.zeros(len(points), int)
        i, k = tree.query(shapely.points(points), predicate='within')
        out[i] = k + 1
        return out
    left, right = there(mid + 0.02 * side), there(mid - 0.02 * side)
    is_ = left != right
    a, b, long, mid, left, right = (q[is_] for q in (a, b, long, mid, left, right))
    # how far along its wall each piece begins and ends
    sides, facts = [], []
    for k, q in enumerate([*houses, *shapes]):
        for points, far in runs(q):
            for i in range(len(points) - 1):
                if far[i + 1] - far[i] > 1e-6:
                    sides.append(LineString(points[i:i + 2]))
                    facts.append((*points[i], *points[i + 1], far[i], far[-1], k < len(houses)))
    facts = np.array(facts, float)
    walls = np.zeros((len(a), 8), 'f4')
    walls[:, :2], walls[:, 2:4], walls[:, 5] = a, b, long
    walls[:, 4] = 0
    i, k = shapely.STRtree(sides).query(shapely.points(mid), predicate='dwithin', distance=0.03)
    order = np.lexsort((facts[k, 5], facts[k, 6]))  # the walls of whole houses, then the longest, win
    for i, k in zip(i[order], k[order]):
        f = facts[k]
        d = f[2:4] - f[:2]
        l = np.hypot(*d)
        if abs(np.dot(d / l, (b[i] - a[i]) / long[i])) > 0.97:
            walls[i, 4] = f[4] + np.dot(a[i] - f[:2], d) / l
            walls[i, 5] = f[4] + np.dot(b[i] - f[:2], d) / l
            walls[i, 6] = f[5]
    walls[:, 6] = np.maximum(walls[:, 6], 0.1)
    walls[:, 7] = 0
    ids = np.stack([left, right], 1)

    index = there(np.stack([m.ravel() for m in np.meshgrid(np.arange(N) + MIDDLE[0], np.arange(N) + MIDDLE[1])], 1))
    return np.where(index > 0, index + first_roof, 0), walls[:, :7], np.where(ids > 0, ids + first_roof, 0)


def today():
    """@return the outlines of the houses of today and of those that came after 2020"""
    later = picture('later') / 4.
    now, new = [], []
    for q in json.loads(p.fetch('osm.json', ''))['elements']:
        t = q.get('tags', {})
        if 'building' not in t or t['building'] in ('roof', 'construction', 'no'):
            continue
        rings_ = [r for r in p.outlines(q) if len(r[0]) > 3]
        if not rings_:
            continue
        shape = unary_union([shapely.make_valid(Polygon([(x / 2, y / 2) for x, y in r])) for r, outer in rings_ if outer] or [Polygon()])
        holes = [shapely.make_valid(Polygon([(x / 2, y / 2) for x, y in r])) for r, outer in rings_ if not outer]
        shape = shape.difference(unary_union(holes)) if holes else shape
        for g in polygons(shape.intersection(box(2, 2, N - 2, N - 2))):
            g = g.simplify(0.12)
            if g.area < 8:
                continue
            x, y = cells(g)
            is_ = len(x) and np.mean(later[y.astype(int), x.astype(int)] > 0) > 0.6
            (new if is_ else now).append(g)
    return now, new


def outlines(sdf, tolerance, least):
    return [g for outer, holes in c.outlines(sdf < 128, tolerance, least) for g in polygons(shapely.make_valid(Polygon([(x / 2, y / 2) for x, y in outer], [[(x / 2, y / 2) for x, y in h] for h in holes])))]


def usual(numbers, q):
    """@return the number that most of a house has"""
    x, y = cells(q)
    if len(x) == 0:
        m = q.representative_point()
        x, y = np.array([m.x]), np.array([m.y])
    return int(np.bincount(numbers[y.astype(int), x.astype(int)]).argmax())


def gable(q, turn, level, along):
    """The roof of an old house, with its ridge along the block. How steep it is, is a guess."""
    r = affinity.rotate(q, -turn, origin=(0, 0), use_radians=True)
    x0, y0, x1, y1 = r.bounds
    if not along:  # so that the ridge always runs along the first axis
        turn += math.pi / 2
        x0, y0, x1, y1 = affinity.rotate(q, -turn, origin=(0, 0), use_radians=True).bounds
    m = affinity.rotate(Point((x0 + x1) / 2, (y0 + y1) / 2), turn, origin=(0, 0), use_radians=True)
    half = (y1 - y0) / 2
    return (level, half, CAP, m.x, m.y, -0.8), turn, level + min(CAP, 0.8 * half)


def everything():
    """@return the houses of today, also those that only the laser saw, and the newer ones"""
    now, new = today()
    known = shapely.STRtree([g.buffer(0.6) for g in now + new])
    more = []
    for g in outlines(picture('edges_now')[..., 0], 0.5, 12):
        near = known.geometries[known.query(g, predicate='intersects')]
        more += [q for q in polygons(g.difference(unary_union(near)).buffer(-1).buffer(1, join_style='mitre')) if q.area > 25]
    print('houses', len(now), 'new', len(new), 'not on the map', len(more), flush=True)
    return apart(now + [q.simplify(0.3) for q in more]), apart(new)


def one(k, now, new):
    """@return the roofs, middles, walls and sides of a layer"""
    global rng
    rng = np.random.default_rng(1889 + k)
    ground = picture('ground') / 50.
    high = nd.median_filter(picture('roofs') / 4., 3) + ground
    was = picture('was') / 4. + ground
    later = picture('later') / 4.
    skins, kinds, times = picture('houses'), picture('kinds'), picture('times')
    past, then = picture('edges_old'), picture('edges_then')
    walls_, walls_then = picture('walls') / 4., picture('walls_then') / 4.
    guesses = [walls_[..., 0], walls_[..., 1], walls_[..., 2], walls_then[..., 0], walls_then[..., 1]]
    outs = [past[..., 0], past[..., 1], past[..., 2], then[..., 0], then[..., 1]]
    years = [usual(kinds[..., 1], q) for q in now]
    parts, whole = [], []
    if k < 3:
        whole = [now, apart(outlines(past[..., 3], 0.7, 20)), new][k]
    else:
        code = max(1, (1650, 1809, 1850, 1889, 1955)[k - 3] - 1765)
        stand = unary_union([q.buffer(0.3) for q, y in zip(now, years) if 0 < y <= code])  # these have their own shape
        for q in outlines(outs[k - 3], 0.8 if k > 3 else 0.6, 12):
            whole += [g.simplify(0.2) for g in polygons(q.difference(stand).buffer(-0.8).buffer(0.8, join_style='mitre')) if g.area > 12]
        whole = apart(whole)
    for q in whole:
        x, y = cells(q)
        if len(x) == 0:
            continue
        x, y = x.astype(int), y.astype(int)
        base = float(np.percentile(ground[y, x], 10))
        far, year, came = int(np.median(kinds[y, x, 0])), usual(kinds[..., 1], q) if k == 0 else 0, usual(times[..., 0], q)
        if k == 2:
            v = later[y, x]
            m = q.representative_point()
            got = [(q, (float(np.median(v[v > 0])) if (v > 0).any() else 9., 0, 0, m.x, m.y, 0), axis(q))]
        elif k < 2:
            got = [(g, (r[0] - base, *r[1:]), turn) for g, r, turn in house(q, [high, was][k])]
        else:
            got = plots(q)
            turn = got[0][1]
            x0, y0, x1, y1 = affinity.rotate(q, -turn, origin=(0, 0), use_radians=True).bounds
            got = [(g, None, turn) for g, turn in got]
        first = len(parts)
        for g, r, turn in got:
            if k < 3:
                p_ = np.array(g.exterior.coords)
                h = tall(r, p_[:, 0], p_[:, 1], turn)
                top = max(h.max(), r[0] if r[5] else 0)
                eaves = max(0.5, r[0] if not (r[1] or r[2] or r[5]) else h.min() if r[5] == 0 else h.max())
                skin = usual(skins, g)
                skin, plot = skin & 127, skin >> 7
            else:
                cx, cy = (c_.astype(int) for c_ in cells(g))
                if len(cx) == 0:
                    cx, cy = x, y
                v = guesses[k - 3][cy, cx]
                base, far, came = float(np.percentile(ground[cy, cx], 10)), int(np.median(kinds[cy, cx, 0])), int(np.bincount(times[cy, cx, 0]).argmax())
                eaves = float(np.median(v[v > 0])) if (v > 0).any() else 7.
                r, turn, top = gable(g, turn, eaves, x1 - x0 > y1 - y0)
                skin, plot = 0, int(rng.integers(64))
            look = usual(times[..., 1], g)
            parts.append((g, [*r, math.cos(turn), math.sin(turn), eaves, skin, plot + 64 * look, top, base, far, year, came, eaves]))
        if k < 3 and len(parts) > first:  # all parts of a house have the storeys of its main part
            mine = sorted((r[8], g.area) for g, r in parts[first:])
            half, main = sum(a for _, a in mine) / 2, mine[-1][0]
            for h, a in mine:
                half -= a
                if half <= 0:
                    main = h
                    break
            for _, r in parts[first:]:
                r[16] = main
    print('layer', k, 'houses', len(whole), 'parts', len(parts), 'sloping', sum(1 for q in parts if q[1][1] or q[1][2]), 'pointed', sum(1 for q in parts if q[1][5] > 0), flush=True)
    index, lines, ids = layer(parts, whole, 0)
    return np.array([r for _, r in parts], 'f4'), index, np.round(lines * 256) / 256, ids


def green(houses_, top):
    """@param houses_ where houses stand @param top how high it is above the ground @return the same with only the trees: what sticks to a house like a thin strip, is its edge, or something at its wall"""
    y, x = np.mgrid[-2:3, -2:3]
    far = nd.distance_transform_edt(~houses_)
    m = (top > 1.5) & (far > 1.5)
    wide = nd.binary_opening(m, x * x + y * y < 7) | (m & (far > 7))
    label, n = nd.label(wide)
    out = np.append(0, nd.maximum(far, label, np.arange(1, n + 1)))[label] > 4.5
    return np.where(out & (top < 34), top, 0)


def places():
    """@return the same as one, for the houses of Old Trafford, the Etihad Stadium and the university. In a square of the size of the city they lie beside each other"""
    ground, top = (np.zeros((N, N), 'f4') for _ in range(2))
    side = around.SIDE
    whole, tags = [], []
    for i, (name, (x, y)) in enumerate(around.PLACES.items()):
        box_ = (slice(100, 100 + side), slice(100 + 700 * i, 100 + 700 * i + side))
        ground[box_] = picture('around')[i * side:(i + 1) * side] / 50.
        top[box_] = picture('around_top')[i * side:(i + 1) * side] / 4.
        for q in around.shapes(name, x, y):
            t = q.get('tags', {})
            if 'building' not in t or t['building'] in ('roof', 'construction', 'no'):
                continue
            to = lambda r: [(a / 2 - N / 2 - x + side / 2 + 100 + 700 * i, b / 2 - N / 2 + y + side / 2 + 100) for a, b in r]
            r = [(to(r), outer) for r, outer in p.outlines(q) if len(r) > 3]
            shape = unary_union([shapely.make_valid(Polygon(a)) for a, outer in r if outer] or [Polygon()]).difference(unary_union([shapely.make_valid(Polygon(a)) for a, outer in r if not outer] or [Polygon()]))
            shape = shape.intersection(box(103 + 700 * i, 103, 97 + 700 * i + side, 97 + side)).simplify(0.12)
            whole += [(g, t) for g in polygons(shape) if g.area > 8]
    high = nd.median_filter(top, 3) + ground
    whole.sort(key=lambda g: g[0].area)
    parts, all_, arenas = [], [], []
    r = np.random.default_rng(1824)
    tree = shapely.STRtree([g for g, _ in whole])
    for i, (g, t) in enumerate(whole):
        g = g.difference(unary_union([whole[k][0] for k in tree.query(g, predicate='intersects') if k < i]))
        arena = 'stadium' in (t['building'], t.get('leisure')) or 'Old Trafford' in t.get('name', '') or 'Stadium' in t.get('name', '')
        wall = 'metal1' if arena else None
        if arena and g.area > 9000:
            arenas.append(g)
        for q in polygons(g):
            x, y = (a.astype(int) for a in cells(q))
            if len(x) < 5:
                continue
            base = float(np.percentile(ground[y, x], 10))
            wall = wall or r.choice(houses.walls(t, float(np.median(top[y, x])), p.year_of(t.get('start_date', '')) or 0))
            plot, first = int(r.integers(64)), len(parts)
            for part, s, turn in house(q, high):
                s = (s[0] - base, *s[1:])
                h = tall(s, *np.array(part.exterior.coords).T, turn)
                eaves = max(0.5, s[0] if not (s[1] or s[2] or s[5]) else h.min() if s[5] == 0 else h.max())
                parts.append((part, [*s, math.cos(turn), math.sin(turn), eaves, houses.WALLS.index(wall) + 1, plot, max(h.max(), s[0] if s[5] else 0), base, 0, 0, 0, float(np.median(top[y, x]))]))
            all_.append(q)
    index, lines, ids = layer(parts, all_, 0)
    house_ = index.reshape(N, N) > 0
    inside = features.rasterize([q.convex_hull for q in arenas], out_shape=(N, N)) > 0
    seats = inside & ~house_
    ground = np.where(seats, ground + np.where(top < 25, top, 0), ground)  # the stands around the grass
    trees = np.where(inside, 0, green(house_, top))
    Image.fromarray((np.vstack([ground[100:100 + side, 100 + 700 * i:100 + 700 * i + side] for i in range(3)]) * 50).round().astype('uint16')).save(f'{OUT}/around_ground.png')
    Image.fromarray(np.clip(np.vstack([trees[100:100 + side, 100 + 700 * i:100 + 700 * i + side] for i in range(3)]) * 4, 0, 255).astype('uint8')).save(f'{OUT}/around_trees.png', optimize=True)
    print('places', 'houses', len(all_), 'parts', len(parts), flush=True)
    return np.array([a for _, a in parts], 'f4'), index, np.round(lines * 256) / 256, ids


def main():
    now, new = everything()
    with multiprocessing.Pool(8) as pool:
        last = pool.apply_async(places)
        all_ = pool.starmap(one, [(k, now, new) for k in range(8)], 1) + [last.get()]
    trees = green(all_[0][1].reshape(N, N) > 0, picture('roofs') / 4.)
    Image.fromarray(np.clip(trees * 4, 0, 255).astype('uint8')).save(f'{OUT}/trees.png', optimize=True)
    first = np.cumsum([0] + [len(q[0]) for q in all_])
    roofs = np.concatenate([np.zeros((1, 17), 'f4')] + [q[0] for q in all_])
    layers = [np.diff(np.where(q[1] > 0, q[1] + f, 0), prepend=0) for q, f in zip(all_, first)]
    walls, many = [q[2] for q in all_], [len(q[2]) for q in all_]
    sides = [np.where(q[3] > 0, q[3] + f, 0) for q, f in zip(all_, first)]
    with gzip.open(f'{OUT}/shapes.gz', 'wb', 9) as f:
        f.write(np.array([len(roofs), *many], '<i4').tobytes())
        for part in layers:
            f.write(part.astype('<i4').tobytes())
        f.write(roofs.astype('<f4').tobytes())
        f.write(np.concatenate(walls).astype('<f4').tobytes())
        f.write(np.concatenate(sides).astype('<i4').tobytes())
    print('roofs', len(roofs), 'walls', sum(many), os.path.getsize(f'{OUT}/shapes.gz') // 1024, 'KB')


if __name__ == '__main__':
    main()
