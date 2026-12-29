"""Finds the houses on two more plans of the Ordnance Survey, surveyed around 1889 and revised mostly from 1951 to 1955, and gives every wall one straight direction.
Run it after streets.py, with the same folder."""
import concurrent.futures as cf, http.client, io, json, math, os, threading, time, urllib.parse
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio import features
from rasterio.transform import from_origin, Affine
from rasterio.warp import reproject, Resampling
from scipy import ndimage as nd
import prepare as p
import streets as s

N, M, HALF, CX, CY, OUT = p.N, p.M, p.HALF, p.CX, p.CY, p.OUT
TILES = 'https://mapseries-tilesets.s3.amazonaws.com/'
LAYERS = {'1889': (TILES + 'os/town-england/North', 'nls:OS_Town_Plans_Eng_500_WFS'), '1955': ('https://geo.nls.uk/maps/os/1250_B_2eng', 'nls:National_Grid_WFS_1250_B')}
ZOOM = 18
# the next editions have the sheets that the tiles do not: four of 1889, one of 1955
LATER = {'1889': TILES + '25_inch/25_inch_holes_england', '1955': 'https://geo.nls.uk/maps/os/1250_C'}


def plan(name):
    """@return how bright the plan is in each half meter"""
    path = f'{s.MADE}/plan{name}.png'
    if os.path.exists(path):
        return np.array(Image.open(path)).astype('f4')
    to = Transformer.from_crs(27700, 3857, always_xy=True)
    xs, ys = to.transform([CX - HALF, CX + HALF] * 2, [CY - HALF, CY - HALF, CY + HALF, CY + HALF])
    size = 2 * p.WEB / 2 ** ZOOM
    a, b, c, d = int((min(xs) + p.WEB) / size), int((max(xs) + p.WEB) / size), int((p.WEB - max(ys)) / size), int((p.WEB - min(ys)) / size)
    src = np.full(((d - c + 1) * 256, (b - a + 1) * 256), 235, 'uint8')
    at = [(i, j) for i in range(a, b + 1) for j in range(c, d + 1)]
    missing, later = 0, np.zeros(src.shape, bool)
    with cf.ThreadPoolExecutor(1 if 'geo.nls' in LAYERS[name][0] else 4) as many:  # the library's own server wants to be asked slowly
        for (i, j), raw in zip(at, many.map(lambda k: tile(name, *k), at)):
            box = np.s_[(j - c) * 256:(j - c + 1) * 256, (i - a) * 256:(i - a + 1) * 256]
            grey, there = np.full((256, 256), 235, 'uint8'), np.zeros((256, 256), bool)
            if raw:
                im = np.array(Image.open(io.BytesIO(raw)).convert('LA'))
                grey, there = im[..., 0], im[..., 1] > 128
            if not there.all():
                missing += 1
                raw = tile('later' + name, i, j)
                if raw:
                    grey = np.where(there, grey, np.array(Image.open(io.BytesIO(raw)).convert('L')))
                    later[box] = ~there
                    there = np.ones_like(there)
            src[box] = np.where(there, grey, 235)
    print(name, len(at), 'tiles,', missing, 'missing')
    out = np.zeros((M, M), 'uint8')
    reproject(src, out, src_transform=Affine(size / 256, 0, a * size - p.WEB, 0, -size / 256, p.WEB - c * size), src_crs='EPSG:3857',
              dst_transform=from_origin(CX - HALF, CY + HALF, .5, .5), dst_crs='EPSG:27700', resampling=Resampling.average)
    Image.fromarray(out).save(path)
    if later.any():
        part = np.zeros((M, M), 'uint8')
        reproject(later.astype('uint8'), part, src_transform=Affine(size / 256, 0, a * size - p.WEB, 0, -size / 256, p.WEB - c * size), src_crs='EPSG:3857',
                  dst_transform=from_origin(CX - HALF, CY + HALF, .5, .5), dst_crs='EPSG:27700', resampling=Resampling.nearest)
        Image.fromarray(part * 255).save(f'{s.MADE}/later{name}.png')
    return out.astype('f4')


lines = threading.local()


def ask(url):
    """Keeps the line to a server open for the next question."""
    host, path = url.removeprefix('https://').split('/', 1)
    try:
        line = getattr(lines, host, None) or http.client.HTTPSConnection(host, timeout=6)
        setattr(lines, host, line)
        line.request('GET', '/' + path, headers={'User-Agent': 'demo-research/1.0'})
        answer = line.getresponse()
        return answer.status, answer.read()
    except (OSError, http.client.HTTPException):
        setattr(lines, host, None)
        return 0, b''


def tile(name, i, j):
    path = f'{p.KEEP}/tiles/{name}_{ZOOM}_{i}_{j}.png'
    if os.path.exists(path):
        return open(path, 'rb').read()
    for n in range(12):
        code, body = ask(f'{LAYERS[name][0] if name in LAYERS else LATER[name[5:]]}/{ZOOM}/{i}/{j}.png')
        if code in (200, 403, 404):
            break
        time.sleep(1 if code == 0 else 10)
    else:
        raise OSError(f'{name} {i} {j}: {code}')
    body = body if code == 200 else b''
    open(path, 'wb').write(body)
    return body


def sheets(name):
    """@return a number for each half meter's sheet"""
    q = dict(service='WFS', version='1.1.0', request='GetFeature', typename=LAYERS[name][1], outputFormat='application/json', srsname='EPSG:4326', bbox='-2.2667,53.4667,-2.2215,53.4936,EPSG:4326')
    found = json.loads(p.fetch(f'sheets{name}.json', 'https://geoserver.nls.uk/geoserver/wfs?' + urllib.parse.urlencode(q)))['features']
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    out = Image.new('I', (M, M))
    pen = ImageDraw.Draw(out)
    for n, f in enumerate(found):
        for part in f['geometry']['coordinates']:
            x, y = to.transform(*np.array(part[0]).T)
            pen.polygon([(2 * (a - CX + HALF), 2 * (CY + HALF - b)) for a, b in zip(x, y)], fill=n + 1)
    out = np.array(out)
    out = out[tuple(nd.distance_transform_edt(out == 0, return_distances=False, return_indices=True))]
    later = f'{s.MADE}/later{name}.png'
    return np.where(np.array(Image.open(later)) > 0, out + 1000, out) if os.path.exists(later) else out


def houses(ink, numbers, dots=False):
    """On these plans, houses are grey. Letters and lines are thin, and a median takes them away."""
    calm = nd.median_filter(ink, 7)
    numbers_later = np.unique(numbers[numbers >= 1000]) if dots else [0]
    mask = np.zeros(ink.shape, bool)
    for n in np.unique(numbers):
        yy, xx = np.where(numbers == n)
        if len(yy) < 5000:
            continue
        box = np.s_[yy.min():yy.max() + 1, xx.min():xx.max() + 1]
        own, g = numbers[box] == n, calm[box]
        paper = np.percentile(g[own], 96)
        count, edge = np.histogram(paper - g[own], 120, (-5, 115))
        mid = (edge[1:] + edge[:-1]) / 2
        low, total = np.cumsum(count), np.cumsum(count * mid)
        cut = mid[((total[-1] * low / low[-1] - total) ** 2 / np.maximum(low * (low[-1] - low), 1)).argmax()]
        if n < 1000 or len(numbers_later) == 1:
            mask[box] |= own & (paper - g > np.clip(cut, 8, 40))
        else:  # the later plan has only fine dots, and thick black rails
            mask[box] |= own & (paper - g > 8.5) & (paper - g < 45)
    mask = nd.binary_opening(nd.binary_closing(mask, np.ones((5, 5))), np.ones((6, 6)))
    mask = p.keep_big(~p.keep_big(~mask, 60), 120)
    parts, n = nd.label(mask)
    wide = nd.maximum(nd.distance_transform_edt(mask), parts, np.arange(n + 1))
    return mask & (wide[parts] > 4.6)  # stripes between rails are not wider


def outlines(mask, tolerance, least=20):
    """@return the straight outlines around a mask of half meters, in half meters"""
    out = []
    for g, _ in features.shapes(mask.astype('uint8'), mask=mask, connectivity=4):
        one = s.shape(g).buffer(1.2).buffer(-2.4).buffer(1.2).simplify(tolerance * 2)
        for part in getattr(one, 'geoms', [one]):
            if not part.is_empty and part.area > 4 * least:
                out.append((part.exterior.coords, [h.coords for h in part.interiors if s.shape({'type': 'Polygon', 'coordinates': [h.coords]}).area > 48]))
    return out


def fill(rings):
    out = Image.new('1', (2 * M, 2 * M))
    pen = ImageDraw.Draw(out)
    for outer, holes in rings:
        pen.polygon([(2 * x, 2 * y) for x, y in outer], fill=1)
        for h in holes:
            pen.polygon([(2 * x, 2 * y) for x, y in h], fill=0)
    return np.array(out)


def directions(rings, mask):
    """@return where the nearest wall looks to, 256 steps around from east over north"""
    lines, angles = Image.new('I', (M, M)), [0]
    pen = ImageDraw.Draw(lines)
    for ring in (r for outer, holes in rings for r in (outer, *holes)):
        for a, b in zip(ring, ring[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            long = math.hypot(dx, dy)
            if long < 0.5:
                continue
            nx, ny = dy / long, -dx / long  # in the picture; it has to look away from the house
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            inside = lambda f: mask[min(M - 1, max(0, int(my + f * ny))), min(M - 1, max(0, int(mx + f * nx)))]
            if inside(2) and not inside(-2):
                nx, ny = -nx, -ny
            angles.append(round(math.atan2(-ny, nx) / 2 / math.pi * 256) % 256)
            pen.line([a, b], fill=len(angles) - 1)
    lines = np.array(lines)
    at = nd.distance_transform_edt(lines == 0, return_distances=False, return_indices=True)
    return np.array(angles, 'uint8')[lines[tuple(at)]]


def walls(mask, guess, measured, most):
    """@return how high the walls are, in meters. If a block of houses has the same outline in 2002, it is probably the same, and each plot of it gets its measured height, up to the most that was usual then. The others are a guess"""
    tall = nd.binary_opening(measured > 3, np.ones((3, 3)))
    parts, n = nd.label(mask)
    around = nd.grey_dilation(parts, (7, 7))
    both, own = np.bincount(parts[tall], minlength=n + 1), np.bincount(parts.ravel(), minlength=n + 1)
    beside = np.bincount(around[tall & ~mask], minlength=n + 1)
    same = (both > 0.88 * own) & (beside < 0.10 * own)
    same[0] = False
    plots = np.unique(s.plots(11, 77), return_inverse=True)[1].reshape(mask.shape) + 1
    plots = np.where(same[parts], plots, 0)
    high = nd.median(measured, plots, np.arange(plots.max() + 1))[plots] - 1.5  # a part of it is the roof
    use = (plots > 0) & (high > 4) & (high < most)
    print('  blocks that look the same in 2002:', same.sum(), 'of', n, 'with', round(use.sum() / 1e4, 1), 'hectares')
    return np.where(use, high, guess)


def main():
    old, now = (np.array(Image.open(f'{OUT}/edges_{n}.png')) for n in ('old', 'now'))
    ground = s.picture('ground') / 50.
    angles, sides, tops, maps = {}, {}, {}, {}
    for k, name, tolerance in ((0, '1650', 1.0), (1, '1809', 1.3), (2, '1850', 1.4)):
        rings = outlines(old[..., k] < 128, tolerance, 12)
        exact = fill(rings)
        old[..., k] = s.edges(exact)
        angles[name] = directions(rings, exact[::2, ::2])
    then = s.flight(2002) - ground
    then = np.where(np.isfinite(then), then, 0)
    then = nd.median_filter(then, 3)
    for k, name in enumerate(LAYERS):
        ink, numbers = plan(name), sheets(name)
        rings = outlines(houses(ink, numbers, name == '1889'), 0.8)
        exact = fill(rings)
        sides[name] = s.edges(exact)
        half = exact[::2, ::2]
        angles[name] = directions(rings, half)
        m = s.whole(exact)
        big = nd.binary_dilation(nd.binary_opening(m, np.ones((19, 19))), iterations=2) & m
        guess = np.where(m, (7 + 4 * s.plots(9, 20 + k)) + np.where(big, 3 + 5 * s.plots(60, 30 + k), 0), 0)
        code = np.array(Image.open(f'{OUT}/kinds.png'))[..., 1]
        print(name, 'hectares of houses', m.sum() / 1e4)
        w = walls(m, guess, np.where(code > int(name) - 1765, 0, then), (24, 36)[k])  # not of buildings that came later
        tops[name] = s.spread(np.clip(np.round(4 * w), 0, 255), m, 3)
        maps[name] = np.clip((ink - 60) / (np.percentile(ink, 90) - 60), 0, 1) * 255
    rings = outlines(np.minimum(now[..., 0], now[..., 1]) < 128, 0.5, 6)
    today = directions(rings, np.minimum(now[..., 0], now[..., 1]) < 128)
    gone = directions(outlines(old[..., 3] < 128, 0.5, 6), old[..., 3] < 128)
    near = np.minimum(now[..., 0], now[..., 1]).astype(int) - 128 < np.maximum(24, old[..., 3].astype(int) - 128)
    today = np.where(near, today, gone)
    s_ = lambda name, *bands: Image.fromarray(np.stack(bands, -1).astype('uint8') if len(bands) > 1 else bands[0].astype('uint8')).save(f'{OUT}/{name}', optimize=True)
    s_('edges_old.png', *np.moveaxis(old, -1, 0))
    s_('edges_then.png', sides['1889'], sides['1955'], angles['1955'], today)
    s_('angles.png', angles['1650'], angles['1809'], angles['1850'], angles['1889'])
    s_('walls_then.png', tops['1889'], tops['1955'], tops['1955'] * 0)
    for name in LAYERS:
        Image.fromarray(maps[name].astype('uint8')).save(f'{OUT}/map{name}.jpg', quality=82)
    for f in ('edges_old.png', 'edges_then.png', 'angles.png', 'walls_then.png', 'map1889.jpg', 'map1955.jpg'):
        print(f, os.path.getsize(f'{OUT}/{f}') // 1024, 'KB')


if __name__ == '__main__':
    main()
