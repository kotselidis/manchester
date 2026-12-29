"""Makes what one needs to stand in the streets: exact edges of the houses, their heights in 2002, 2020 and today, trees and roads.
Run it after prepare.py, with the same folder."""
import csv, heapq, io, json, os, sys, zipfile
import numpy as np, rasterio, shapely
from PIL import Image, ImageDraw
from rasterio import features
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy import ndimage as nd
from shapely.geometry import shape
import prepare as p

N, HALF, CX, CY, OUT = p.N, p.HALF, p.CX, p.CY, p.OUT
MADE = os.path.join(p.KEEP, 'made')
K = 4  # pixels per meter while drawing
ROADS = {'motorway': 11, 'motorway_link': 7, 'trunk': 10, 'trunk_link': 6, 'primary': 9, 'primary_link': 6, 'secondary': 8, 'secondary_link': 6, 'tertiary': 7.5, 'tertiary_link': 5, 'unclassified': 6, 'residential': 5.5, 'living_street': 5, 'busway': 6}


def picture(name):
    return np.array(Image.open(f'{MADE}/{name}.png'))


def edges(mask):
    """@return for each half meter how far it is to the edge, 128 there, 16 steps per meter, less inside"""
    d = nd.distance_transform_edt(~mask).astype('f4') - nd.distance_transform_edt(mask).astype('f4')
    d = nd.gaussian_filter(d / K, 1.2)
    n = d.shape[0] // (K // 2)
    d = d.reshape(n, K // 2, n, K // 2).mean((1, 3))
    return np.clip(np.round(128 + 16 * d), 0, 255).astype('uint8')


def curbs(lines):
    """@param lines the middle of each road in meters, and how wide it is @return the same as edges, for the edge of the roads, but with 64 steps per meter. It is measured to the line itself, so that curbs are straight"""
    area = shapely.union_all([shapely.LineString(q).buffer(wide / 2, quad_segs=12) for q, wide in lines if len(q) > 1])
    area = area.buffer(4, quad_segs=12).buffer(-4, quad_segs=12).simplify(0.02)  # curbs go around a corner in a curve
    rough = Image.new('1', (2 * N, 2 * N))
    pen = ImageDraw.Draw(rough)
    segments = []
    for g in getattr(area, 'geoms', [area]):
        for i, ring in enumerate([g.exterior, *g.interiors]):
            q = np.array(ring.coords)
            pen.polygon([(2 * x - 0.5, 2 * y - 0.5) for x, y in q], fill=0 if i else 1)
            segments.append(np.stack([q[:-1], q[1:]], 1))
    rough, tree = np.array(rough), shapely.STRtree(shapely.linestrings(np.concatenate(segments)))
    d = (nd.distance_transform_edt(~rough) - nd.distance_transform_edt(rough)).astype('f4') / 2
    y, x = np.nonzero(np.abs(d) < 3)
    points = shapely.points(x / 2 + 0.25, y / 2 + 0.25)
    (at, _), far = tree.query_nearest(points, all_matches=False, return_distance=True)
    shapely.prepare(area)
    d[y[at], x[at]] = np.where(shapely.contains(area, points[at]), -far, far)
    return np.clip(np.round(128 + 64 * d), 0, 255).astype('uint8')


def middle(s, t):
    """@return the middle lines of a road of the map with their width in meters"""
    if t.get('highway') not in ROADS or t.get('tunnel') == 'yes':
        return []
    lanes = number(t.get('lanes', ''))
    return [([(x / 2, y / 2) for x, y in ring], max(ROADS[t['highway']], 3.1 * lanes if lanes else 0)) for ring, _ in p.outlines(s)]


def straight(mask, tolerance, least):
    """The houses of an old map have ragged edges, so their outlines are made of straight walls."""
    out = Image.new('1', (N * K, N * K))
    pen = ImageDraw.Draw(out)
    for g, v in features.shapes(mask.astype('uint8'), mask=mask, connectivity=4):
        one = shape(g).buffer(0.7).buffer(-1.4).buffer(0.7).simplify(tolerance)
        for part in getattr(one, 'geoms', [one]):
            if part.is_empty or part.area < least:
                continue
            pen.polygon([(x * K, y * K) for x, y in part.exterior.coords], fill=1)
            for hole in part.interiors:
                if abs(shape({'type': 'Polygon', 'coordinates': [hole.coords]}).area) > 12:
                    pen.polygon([(x * K, y * K) for x, y in hole.coords], fill=0)
    return np.array(out)


def spread(high, good, far):
    """Takes the height of the nearest good cell, so that walls stand upright up to the edge."""
    d, at = nd.distance_transform_edt(~good, return_indices=True)
    return np.where(d <= far, high[tuple(at)], 0)


def whole(mask):
    n = mask.shape[0] // N
    return mask.reshape(N, n, N, n).mean((1, 3)) > 0.5


def plots(size, seed):
    """@return a number from 0 to 1 for each plot of land of about that size"""
    r = np.random.default_rng(seed)
    n = N // size + 2
    points = (np.stack(np.mgrid[0:n, 0:n], -1) + r.random((n, n, 2))) * size
    seeds = np.full((N, N), True)
    ij = np.clip(points.reshape(-1, 2).astype(int), 0, N - 1)
    seeds[ij[:, 0], ij[:, 1]] = False
    _, at = nd.distance_transform_edt(seeds, return_indices=True)
    return r.random((N, N))[tuple(at)]


def flat(roof, inside):
    """The laser sees roofs a little uneven. @return them with even surfaces and straight edges, but with their steps, gables and towers"""
    out = roof.copy()
    for size in (3, 5, 5):
        around = nd.percentile_filter(np.where(inside, out, 0), 50, size)
        full = nd.uniform_filter(inside.astype('f4'), size) > 0.95
        thin = np.abs(around - out) > 4  # chimneys and towers stay
        out = np.where(inside & full & ~thin, around, out)
    # cells near the outer edge take the height of the roof behind them
    deep = nd.binary_erosion(inside, iterations=2)
    return np.where(inside & ~deep, spread(out, deep, 4), out)


def flight(year):
    out = np.full((N, N), np.nan, 'f4')
    for tile in ('SJ8095', 'SJ8595'):
        path = f'lidar/tiles_dsm_{year}_{tile}.zip'
        try:
            files = zipfile.ZipFile(io.BytesIO(p.fetch(path, f'{p.SURVEY}lidar_tiles_dsm/{year}/1/{tile}')))
        except Exception:
            continue  # that flight did not cross this tile
        for name in files.namelist():
            if name.lower().endswith('.tif'):
                with rasterio.MemoryFile(files.read(name)) as f, f.open() as r:
                    a = r.read(1).astype('f4')
                    a[(a < -50) | (a > 1500)] = np.nan
                    part = np.full_like(out, np.nan)
                    reproject(a, part, src_transform=r.transform, src_crs='EPSG:27700', src_nodata=np.nan, dst_transform=from_origin(CX - HALF, CY + HALF, 1, 1), dst_crs='EPSG:27700', dst_nodata=np.nan, resampling=0)
                    out = np.where(np.isfinite(part), part, out)
    return out


def number(text):
    try:
        return float(str(text).split(';')[0].replace('m', '').strip())
    except ValueError:
        return None


def style(t, high, year):
    """What the walls may look like: 1 brick, 2 sandstone, 3 glass, 4 concrete, 5 white, 6 dark brick, 7 metal. A guess if the map does not know."""
    material, kind = t.get('building:material', ''), t.get('building', '')
    known = {'brick': 1, 'stone': 2, 'sandstone': 2, 'limestone': 2, 'glass': 3, 'mirror': 3, 'concrete': 4, 'plaster': 5, 'metal': 7, 'steel': 7, 'metal_plates': 7}
    if material in known:
        return known[material]
    if high > 45:
        return 3 if not year or year > 1985 else 4
    if year and year < 1914:
        return 2 if kind in ('church', 'cathedral', 'civic', 'public', 'townhall', 'library') else 1
    if year and year > 1990:
        return 3
    if kind in ('industrial', 'warehouse', 'retail', 'garage', 'garages', 'parking', 'service'):
        return 7 if kind != 'warehouse' else 1
    if kind in ('house', 'terrace', 'semidetached_house', 'detached', 'residential', 'bungalow'):
        return 1
    if kind in ('church', 'cathedral', 'civic'):
        return 2
    return 0


def main():
    r = np.random.default_rng(1650)
    high, when, old, ground = picture('high') / 4., picture('when'), picture('old') / 4., picture('ground') / 50.
    dist, code, house = when[..., 0], when[..., 1].copy(), when[..., 2] > 0
    shapes = json.loads(p.fetch('osm.json', ''))['elements']
    then, between = flight(2002) - ground, {y: flight(y) - ground for y in (2013, 2015)}
    river = Image.new('1', (N, N))
    water, roads, fine = ImageDraw.Draw(river), [], Image.new('1', (N * K, N * K))
    pen = ImageDraw.Draw(fine)
    new = Image.new('1', (N * K, N * K))
    names, later, styles, came = [], np.zeros((N, N), 'f4'), np.zeros((N, N), 'uint8'), np.zeros((N, N), 'uint8')
    count = dict(before=0, after=0, new=0, guessed=0)
    news = []
    for s in shapes:
        t = s.get('tags', {})
        if t.get('natural') == 'water':
            for ring, outer in p.outlines(s):
                if len(ring) > 3:
                    water.polygon([(x / 2, y / 2) for x, y in ring], fill=1 if outer else 0)
        roads += middle(s, t)
        if t.get('highway') in (*ROADS, 'pedestrian', 'service') and t.get('name'):
            for ring, _ in p.outlines(s):
                names.append([t['name'], [[round(x / 2 - HALF), round(HALF - y / 2)] for x, y in ring]])
        if 'building' not in t or t['building'] in ('roof', 'construction', 'no'):
            continue
        rings = [q for q in p.outlines(s) if len(q[0]) > 3]
        if not rings:
            continue
        xs, ys = [x / 2 for q, _ in rings for x, _ in q], [y / 2 for q, _ in rings for _, y in q]
        x0, x1, y0, y1 = max(0, int(min(xs)) - 1), min(N, int(max(xs)) + 2), max(0, int(min(ys)) - 1), min(N, int(max(ys)) + 2)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        one = Image.new('1', (x1 - x0, y1 - y0))
        for q, outer in rings:
            ImageDraw.Draw(one).polygon([(x / 2 - x0, y / 2 - y0) for x, y in q], fill=1 if outer else 0)
        m, box = np.array(one), (slice(y0, y1), slice(x0, x1))
        if m.sum() < 8:
            continue
        now = float(np.median(high[box][m]))
        floors = number(t.get('building:levels', ''))
        said = number(t.get('height', '')) or (floors * 3.2 + 1.5 if floors else None)
        fresh = m.sum() > 60 and (now < 2.5 or (said and floors and floors >= 5 and now < 0.45 * said and p.year_of(t.get('start_date', '2021')) > 2019))
        for q, outer in rings:
            (ImageDraw.Draw(new) if fresh else pen).polygon([(x * K / 2, y * K / 2) for x, y in q], fill=1 if outer else 0)
        if fresh:
            count['new'] += 1
            count['guessed'] += said is None
            later[box][m] = said or 9
            styles[box][m] = 3 if (said or 9) > 30 else 1
            news.append((said or 0, t.get('name', ''), round(np.mean(xs)) - HALF, HALF - round(np.mean(ys))))
            continue
        year = code[box][m].max()
        styles[box][m] = style(t, now, int(year) + 1765 if year > 2 else 1700 if year else 0) or int(r.choice([1, 1, 1, 2, 4, 5, 6]))
        if year:
            continue
        early = np.nanmedian(then[box][m]) if np.isfinite(then[box][m]).any() else now
        if early > 0.55 * now or now < 4:
            count['before'] += 1
            continue
        count['after'] += 1
        a, b = 2003, 2019
        for y, flown in between.items():
            v = flown[box][m]
            if np.isfinite(v).mean() > 0.8:
                a, b = (a, min(b, y - 1)) if np.median(v) > 0.55 * now else (max(a, y), b)
        came[box][m] = r.integers(a, max(a, b) + 1) - 1765
    print(count, sorted(news, reverse=True)[:25])

    river = nd.binary_dilation(np.array(river), iterations=4)
    # what stood in 2002 and does not stand in 2020
    h2 = np.nan_to_num(then)
    h2 = nd.median_filter(np.where(river, 0, h2), 3)
    rough = nd.uniform_filter(np.abs(h2 - nd.median_filter(h2, 5)), 9)
    stood = nd.binary_opening((h2 > 3.5) & (h2 < 130) & (rough < 0.5), np.ones((6, 6)))
    stood = nd.binary_dilation(stood, iterations=2, mask=h2 > 3)
    gone = stood & ((high < 0.55 * h2) | ((came > 0) & house))
    gone = nd.binary_opening(gone, np.ones((6, 6)))
    parts, n = nd.label(gone)
    size = np.bincount(parts.ravel())
    gone &= size[parts] > 90
    left = r.integers(2004, 2018, n + 1) - 1765
    first = nd.minimum(np.where(came > 0, came, 255), parts, np.arange(n + 1))  # it has to go before the next one comes
    left = np.where(first < 255, np.maximum(238, first - 1), left)
    came = np.where(gone & (came == 0), left[parts], came).astype('uint8')
    print('hectares gone since 2002', gone.sum() / 1e4)

    mask = np.array(fine)
    unlisted = house & ~nd.binary_dilation(whole(mask), iterations=3)
    mask |= straight(nd.binary_opening(unlisted, np.ones((4, 4))), 1.2, 60)
    now = whole(mask)
    deep = nd.binary_erosion(now, iterations=2) & (high > 1)
    roof = spread(np.maximum(high, 0), deep | (now & (high > 2.5)), 3)
    roof = np.where(deep, high, np.where(nd.binary_dilation(now, iterations=3), spread(high, deep, 6), 0))
    roof = flat(roof, now)
    small = nd.binary_dilation(now, iterations=2) & (roof == 0)
    roof = np.where(small, nd.maximum_filter(np.where(now, high, 0), 5), roof)
    near = nd.binary_dilation(now, iterations=3)
    _, at = nd.distance_transform_edt(~now, return_indices=True)
    at = tuple(at)
    tree = (high > 2.2) & ~near & ~river
    tree = nd.binary_opening(tree, np.ones((2, 2)))
    crown = nd.gaussian_filter(np.where(tree, high, 0), 0.8)
    out_high = np.where(near, roof, np.where(tree, np.maximum(crown, high * 0.8), 0))
    fresh = np.array(new)
    late = spread(later, later > 0, 3)
    was = spread(np.where(gone, h2, 0), gone, 3)
    styles = np.where(near, styles[at], np.where(late > 0, spread(styles, later > 0, 3), 1))
    came = np.where(near & ~gone, came[at], np.where(was > 0, spread(came, gone, 3), came))
    code, dist = np.where(near, code[at], 0), np.where(near, dist[at], dist)

    save = lambda name, *bands: Image.fromarray(np.stack(bands, -1).astype('uint8') if len(bands) > 1 else bands[0]).save(f'{OUT}/{name}.png', optimize=True)
    save('roofs', np.clip(np.round(out_high * 4), 0, 1023).astype('uint16'))
    save('kinds', dist, code, near * 255)
    save('was', np.clip(np.round(was * 4), 0, 1023).astype('uint16'))
    save('later', np.clip(np.round(late * 4), 0, 1023).astype('uint16'))
    save('times', came, styles, np.zeros((N, N)))

    # the houses on the old maps: the heights are guesses, a little different from plot to plot
    walls, sides = [], []
    for k, (low, more, size, tolerance) in enumerate(((4.2, 1.6, 9, 1.0), (6.0, 3.0, 9, 1.1), (6.4, 3.8, 8, 1.1))):
        m = old[..., k] > 0
        exact = straight(m, tolerance, 25 if k else 12)
        m = whole(exact)
        tall = low + more * plots(size, k)
        big = nd.binary_dilation(nd.binary_opening(m, np.ones((17, 17))), iterations=2) & m
        if k:
            tall = np.where(big, tall + 1.5 + 4 * plots(60, 9 + k), tall)
        walls.append(np.round(spread(tall, m, 3) * 4))
        sides.append(edges(exact))
    save('walls', *walls)
    save('edges_old', *sides, edges(straight(gone, 1.4, 60)))
    save('edges_now', edges(mask), edges(fresh), edges(np.repeat(np.repeat(tree, K, 0), K, 1)), curbs(roads))
    names = [q for q in names if any(abs(x) < HALF and abs(y) < HALF for x, y in q[1])]
    json.dump(names, open(f'{OUT}/streets.json', 'w'), separators=(',', ':'), ensure_ascii=False)
    for f in ('roofs', 'kinds', 'was', 'later', 'times', 'walls', 'edges_old', 'edges_now'):
        print(f, os.path.getsize(f'{OUT}/{f}.png') // 1024, 'KB')


if __name__ == '__main__':
    main()
