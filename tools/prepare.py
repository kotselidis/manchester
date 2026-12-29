"""Makes src/main/resources/data from the open data. Needs rasterio, pyproj, numpy, pillow, scipy.
Downloads are kept in the folder given as the first argument.

Heights: Environment Agency, OGL v3. Plan of 1848-50: Ordnance Survey, scan by the National Library of Scotland, CC BY.
Plan of 1809: R. & W. Dean, scan by the Bibliotheque nationale de France, public domain. Map of about 1650: public domain.
Painting: William Wyld, 1852, public domain. Today: OpenStreetMap, ODbL; Wikidata, CC0; Copernicus Sentinel-2."""
import concurrent.futures as cf
import csv, io, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
import numpy as np, pyproj, rasterio
from PIL import Image, ImageDraw
from pyproj import Transformer
from rasterio.enums import Resampling
from rasterio.transform import Affine, from_origin
from rasterio.warp import reproject
from scipy import ndimage as nd
from scipy.interpolate import RBFInterpolator

pyproj.network.set_network_enabled(True)
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR')
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from rows_1650 import ROWS

OUT = os.path.join(HERE, '../src/main/resources/data')
KEEP = sys.argv[1] if len(sys.argv) > 1 else '.'
CX, CY = 383900, 398200  # the middle of the picture on the British grid, meters
HALF, FAR, STEP = 1500, 5600, 8  # half of the inner square and of the outer one, and meters per cell of the outer one
N, M = 2 * HALF, 4 * HALF  # cells of 1 m, and pixels of 0.5 m
WEB = 20037508.342789244
SURVEY = 'https://environment.data.gov.uk/tiles/collections/survey/'
GROUND, SURFACE = 'lidar_composite_dtm', 'lidar_composite_last_return_dsm'
PLANS = 'https://mapseries-tilesets.s3.amazonaws.com/os/town-england/'
COMMONS = 'https://upload.wikimedia.org/wikipedia/commons/'
SKY = '/vsicurl/https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/30/U/WE/2020/4/S2B_30UWE_20200424_0_L2A/TCI.tif'
LASER = 2020  # the year in which the plane flew


def fetch(name, url, data=None):
    """@return the bytes, from the folder if they are there already"""
    path = os.path.join(KEEP, name)
    if not os.path.exists(path):
        for n in range(6):
            try:
                body = urllib.request.urlopen(urllib.request.Request(url, data, {'User-Agent': 'demo-research/1.0'}), timeout=180).read()
                break
            except urllib.error.HTTPError as e:
                if e.code in (403, 404) and url.startswith(PLANS):
                    body = b''  # the plan has no tile there
                    break
                if e.code != 429:
                    raise
                time.sleep(400)  # the server asks for patience
            except OSError:
                time.sleep(3 * n + 3)
        else:
            raise OSError(url)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'wb').write(body)
    return open(path, 'rb').read()


def heights(product, half, size, cell):
    """Puts the 5 km tiles together, each of them a picture in a zip. @param cell 1 or 2 meters"""
    out = np.full((size, size), np.nan, 'f4')
    onto = from_origin(CX - half, CY + half, 2 * half / size, 2 * half / size)
    for e in range((CX - half) // 5000 * 5000, CX + half, 5000):
        for n in range((CY - half) // 5000 * 5000, CY + half, 5000):
            tile = f"S{'D' if n >= 400000 else 'J'}{e // 1000 % 100:02d}{n // 1000 % 100:02d}"
            files = zipfile.ZipFile(io.BytesIO(fetch(f'lidar/{product}_{cell}_{tile}.zip', f'{SURVEY}{product}/2022/{cell}/{tile}')))
            name = next(f for f in files.namelist() if f.lower().endswith('.tif'))
            with rasterio.MemoryFile(files.read(name)) as f, f.open() as r:
                a = r.read(1).astype('f4')
                a[(a < -50) | (a > 1500)] = np.nan
                part = np.full(out.shape, np.nan, 'f4')
                reproject(a, part, src_transform=r.transform, src_crs='EPSG:27700', src_nodata=np.nan, dst_transform=onto, dst_crs='EPSG:27700', dst_nodata=np.nan,
                          resampling=Resampling.nearest if size == 2 * half else Resampling.average)
                out = np.where(np.isfinite(part), part, out)
    bad = np.isnan(out)
    print(product, 'cells without a height:', bad.sum())
    return out[tuple(nd.distance_transform_edt(bad, return_distances=False, return_indices=True))] if bad.any() else out


# ---- the plan of 1848-50

def plan(half, cell, z):
    to = Transformer.from_crs(27700, 3857, always_xy=True)
    xs, ys = to.transform([CX - half, CX + half] * 2, [CY - half, CY - half, CY + half, CY + half])
    s = 2 * WEB / 2 ** z
    a, b, c, d = int((min(xs) + WEB) / s), int((max(xs) + WEB) / s), int((WEB - max(ys)) / s), int((WEB - min(ys)) / s)
    src = np.zeros((2, (d - c + 1) * 256, (b - a + 1) * 256), 'uint8')
    at = [(i, j) for i in range(a, b + 1) for j in range(c, d + 1)]
    for name in ('Manchester', 'Manchester-248608938'):
        with cf.ThreadPoolExecutor(6) as many:
            for (i, j), raw in zip(at, many.map(lambda k: fetch(f'tiles/{name}_{z}_{k[0]}_{k[1]}.png', f'{PLANS}{name}/{z}/{k[0]}/{k[1]}.png'), at)):
                if raw:
                    im = np.array(Image.open(io.BytesIO(raw)).convert('LA')).transpose(2, 0, 1)
                    old = src[:, (j - c) * 256:(j - c + 1) * 256, (i - a) * 256:(i - a + 1) * 256]
                    new = (im[1] > 200) & (old[1] == 0)
                    old[0][new], old[1][new] = im[0][new], 255
    size = round(2 * half / cell)
    out = np.zeros((2, size, size), 'uint8')
    reproject(src, out, src_transform=Affine(s / 256, 0, a * s - WEB, 0, -s / 256, WEB - c * s), src_crs='EPSG:3857',
              dst_transform=from_origin(CX - half, CY + half, cell, cell), dst_crs='EPSG:27700', resampling=Resampling.average)
    return out[0].astype('f4'), out[1] > 250


# roughly where its sheets meet, in meters from the north-west corner
SHEETS_X, SHEETS_Y = (885, 1852, 2814), (478, 1122, 1764, 2408)


def sheets(ink):
    """The sheets of the plan are not quite square to the grid: follows the step in tone where two of them meet. @return a number for each pixel's sheet"""
    tone = nd.percentile_filter(ink[:M // 4 * 4, :M // 4 * 4].reshape(M // 4, 4, M // 4, 4).max((1, 3)), 60, 9)
    k = np.arange(M // 4)
    numbers = np.zeros((M // 4, M // 4), int)
    for g, edges in ((tone, SHEETS_X), (tone.T, SHEETS_Y)):
        side = np.zeros(g.shape, int)
        for e in edges:
            at, near = [], e // 2
            for y in range(0, M // 4, 25):
                row = np.median(g[y:y + 25, near - 24:near + 24], 0)
                step = np.array([abs(np.median(row[i - 6:i]) - np.median(row[i:i + 6])) for i in range(6, 42)])
                at.append((y + 12, near - 24 + 6 + step.argmax(), step.max()))
            y, x, w = np.array(at).T
            good = w > 4
            for _ in range(5):
                line = np.polyfit(y[good], x[good], 1)
                good = (w > 4) & (np.abs(np.polyval(line, y) - x) < max(1.5, 1.5 * np.median(np.abs(np.polyval(line, y) - x)[good])))
            line = line if good.sum() > 8 and abs(line[0]) < 0.02 else [0, near]
            side += k[None, :] >= np.polyval(line, k)[:, None]
        numbers = numbers * 8 + (side if g is tone else side.T)
    return np.kron(numbers, np.ones((4, 4), int))


def paper_of(ink, numbers):
    """How bright the paper is around each pixel, sheet by sheet."""
    small = ink.reshape(M // 4, 4, M // 4, 4).mean((1, 3))
    number = numbers[::4, ::4]
    paper = np.zeros(small.shape)
    for n in np.unique(number):
        own = number == n
        yy, xx = np.where(own)
        box = np.s_[yy.min():yy.max() + 1, xx.min():xx.max() + 1]
        inner = nd.binary_erosion(own[box], np.ones((3, 3)))
        g = small[box][tuple(nd.distance_transform_edt(~inner, return_distances=False, return_indices=True))]
        p = nd.gaussian_filter(nd.percentile_filter(g, 92, 41, mode='reflect'), 8)
        paper[box] = np.where(own[box], p, paper[box])
    return np.kron(paper, np.ones((4, 4)))


def houses_1850(ink, paper, numbers, rails):
    """On the plan, houses are filled with fine dots, so they are a little darker than the streets."""
    dark = paper - nd.median_filter(ink, 7)
    mask = np.zeros(ink.shape, bool)
    cuts = []
    for n in np.unique(numbers):
        own = numbers == n
        count, edge = np.histogram(dark[own], 100, (-4, 21))
        mid = (edge[1:] + edge[:-1]) / 2
        low, total = np.cumsum(count), np.cumsum(count * mid)
        between = (total[-1] * low / low[-1] - total) ** 2 / np.maximum(low * (low[-1] - low), 1)
        cut = float(np.clip(mid[between.argmax()] * 0.88, 4, 12))
        cuts.append(round(cut, 1))
        mask |= own & (dark > cut)
    print('  how much darker houses are, sheet by sheet:', cuts)
    seams = nd.maximum_filter(numbers, 5) != nd.minimum_filter(numbers, 5)
    mask = nd.binary_opening(nd.binary_closing(mask & ~seams, np.ones((7, 7))), np.ones((9, 9)))
    return keep_big(mask & ~rails, 200)


def keep_big(mask, pixels):
    parts, _ = nd.label(mask)
    return mask & (np.bincount(parts.ravel()) >= pixels)[parts]


# ---- the plan of 1809 and the map of about 1650

def bend(places, scan):
    """@param places east, north, x, y @return a picture of the scan on the British grid, and where each pixel comes from"""
    p, q = places[:, :2] - (CX - HALF, CY + HALF), places[:, 2:]
    ones = lambda a: np.c_[a, np.ones(len(a))]
    m = np.linalg.lstsq(ones(p), q, rcond=None)[0]
    off = q - ones(p) @ m
    print('  straight fit: off by', np.round(np.percentile(np.hypot(*off.T) / math.sqrt(abs(np.linalg.det(m[:2]))), (50, 90)), 1), 'm (half of the places, nine of ten)')
    more = RBFInterpolator(p / 500, off, smoothing=0.02, neighbors=min(40, len(p)))
    yy, xx = np.mgrid[0:M + 1:20, 0:M + 1:20]
    grid = np.c_[xx.ravel() / 2, -yy.ravel() / 2].astype(float)
    uv = (ones(grid) @ m + more(grid / 500)).reshape(*xx.shape, 2)
    i = np.arange(M) / 20
    full = [nd.map_coordinates(uv[..., k], np.meshgrid(i, i, indexing='ij'), order=1) for k in (0, 1)]
    return nd.map_coordinates(scan, full[::-1], order=1, cval=-1), full


def old_scan(name, url, places, frame, levels):
    scan = np.array(Image.open(io.BytesIO(fetch(name, url))).convert('L')).astype('f4')
    ink, (u, v) = bend(places, scan)
    area = Image.new('L', scan.shape[::-1])
    ImageDraw.Draw(area).polygon(frame, fill=1)
    inside = nd.map_coordinates(np.array(area), (v, u), order=0) > 0
    white = np.clip((ink - levels[0]) / (levels[1] - levels[0]), 0, 1)
    return np.where(inside, white, 1), inside, ink, (u, v)


# the rivers and canals of 1809, traced by hand, in 2 m from the north-west corner: how wide, then points
WATER_1809 = [
    (34, [(505, 45), (530, 85), (540, 120), (545, 180), (560, 220), (585, 270), (600, 300), (640, 330), (685, 362), (716, 385)]), (34, [(235, 870), (170, 920), (118, 965), (103, 1010), (98, 1060), (90, 1110), (60, 1165), (0, 1200)]),
    (28, [(35, 330), (25, 420), (18, 500), (18, 560), (0, 590)]), 
    (17, [(715, 390), (740, 382), (765, 387), (790, 388), (825, 370), (845, 340), (862, 310), (868, 290), (855, 255), (880, 240), (905, 245), (930, 225), (990, 215), (1010, 180), (1040, 130), (1080, 95)]),
    (17, [(1500, 985), (1465, 1035), (1410, 1060), (1370, 1062), (1330, 1035), (1300, 1040), (1270, 1070), (1235, 1090)]),
    (17, [(1215, 1100), (1190, 1125), (1165, 1100), (1185, 1060), (1150, 1025), (1110, 1012), (1075, 1035), (1075, 1110), (1050, 1140), (1030, 1100), (1000, 1080), (990, 1135), (970, 1130), (940, 1065), (915, 1045), (885, 1100), (840, 1160), (790, 1168), (765, 1125), (735, 1120), (715, 1140), (690, 1095), (650, 1115), (625, 1180), (600, 1160)]),
    (17, [(600, 1160), (570, 1175), (520, 1190), (490, 1160)]), (17, [(445, 1110), (400, 1133), (345, 1085), (240, 1090), (160, 1112), (100, 1125)]), (17, [(345, 1085), (318, 1040), (325, 1005)]),
    (12, [(265, 1000), (220, 1030), (190, 1090), (150, 1115)]), (12, [(1435, 790), (1340, 795), (1280, 780)])]
NOT_HOUSES_1809 = [  # gardens, ponds and big letters, traced in the same way
    [(745, 75), (805, 75), (805, 240), (745, 240)], [(630, 135), (875, 150), (875, 175), (630, 165)], [(625, 60), (740, 60), (740, 130), (625, 130)],
    [(895, 1262), (978, 1262), (978, 1335), (895, 1335)], [(680, 1180), (735, 1180), (735, 1300), (660, 1300)], [(1310, 1180), (1465, 1240), (1465, 1295), (1330, 1220)],
    [(1270, 1060), (1500, 1060), (1500, 1170), (1290, 1170)], [(100, 1160), (330, 1175), (330, 1190), (100, 1175)], [(910, 1168), (1030, 1185), (1120, 1185), (1120, 1205), (910, 1190)],
    [(50, 720), (240, 800), (240, 860), (130, 800), (50, 740)], [(150, 690), (260, 630), (270, 660), (165, 712)], [(45, 380), (150, 380), (150, 420), (45, 510)], [(0, 0), (260, 0), (260, 345), (0, 345)],
    [(240, 170), (330, 185), (400, 160), (440, 120), (462, 40), (500, 40), (470, 140), (410, 190), (330, 210), (240, 200)], [(960, 990), (1000, 990), (1000, 1030), (960, 1030)], [(1290, 860), (1360, 860), (1360, 935), (1290, 935)],
    [(960, 915), (1055, 915), (1055, 960), (960, 960)]]


def houses_1809(ink, inside, river):
    """On the plan, houses are filled with lines that are close together."""
    dark = nd.gaussian_filter(255 - np.maximum(ink, 0), 2.6) > 116
    not_ = Image.new('L', (M, M))
    pen = ImageDraw.Draw(not_)
    for wide, points in WATER_1809:
        pen.line([(4 * x, 4 * y) for x, y in points], fill=1, width=4 * wide, joint='curve')
    for area in NOT_HOUSES_1809:
        pen.polygon([(4 * x, 4 * y) for x, y in area], fill=1)
    mask = nd.binary_opening(nd.binary_closing(dark, np.ones((3, 3))), np.ones((11, 11)))
    return keep_big(mask & nd.binary_erosion(inside, np.ones((3, 3)), 24) & ~nd.binary_dilation(river, np.ones((3, 3)), 5) & (np.array(not_) == 0), 300)


def houses_1650(uv, shape):
    k = 4
    rows = Image.new('L', (shape[0] * k, shape[1] * k))
    pen = ImageDraw.Draw(rows)
    for wide, points in ROWS:
        pen.line([(x * k, y * k) for x, y in points], fill=1, width=wide * k, joint='curve')
    return nd.map_coordinates(np.array(rows), (uv[1] * k, uv[0] * k), order=0) > 0


def stand(mask, wall, roof):
    """A guess: a wall, and a roof that rises inwards."""
    inside = nd.distance_transform_edt(mask) / 2
    high = np.where(mask, wall + np.minimum(inside * 0.9, roof), 0)
    return high.reshape(N, 2, N, 2).max((1, 3))


# ---- today

NOT_THE_BUILDING = {'Q1006251', 'Q2265733', 'Q7432411', 'Q4753092'}  # there, Wikidata gives the year of the institution
YEARS = {'The Old Wellington Inn': 1999, "Sinclair's Oyster Bar": 1999,  # old houses that were taken to this place then
         'Manchester Central Convention Complex': 1880}  # has two outlines, and only one of them with its year


OLD_NAMES = {'Radisson': 'Free Trade Hall', 'Avro': 'Brownsfield Mill', 'Manchester Central Convention Complex': 'Central Station', 'House of Fraser': 'Kendals', 'Town Hall': 'Salford Town Hall', 'Miller Street Tower': 'CIS Tower',
             'Manchester Crown Court': 'Minshull Street courts', 'Radisson Edwardian': 'Free Trade Hall'}


def year_of(text):
    digits = ''.join(c if c.isdigit() else ' ' for c in text).split()
    years = [int(d[:4]) for d in digits if len(d) >= 4]
    return years[0] if years else None


def outlines(shape):
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    rings = [(shape['geometry'], True)] if 'geometry' in shape else [(m['geometry'], m['role'] != 'inner') for m in shape.get('members', []) if 'geometry' in m]
    out = []
    for g, outer in rings:
        x, y = to.transform([p['lon'] for p in g], [p['lat'] for p in g])
        out.append(([(2 * (a - CX + HALF), 2 * (CY + HALF - b)) for a, b in zip(x, y)], outer))
    return out


def today():
    box = '53.4650,-2.2680,53.4945,-2.2170'
    q = f'[out:json][timeout:120][bbox:{box}];(way["building"];relation["building"];way["building:part"];way["natural"="water"];relation["natural"="water"];way["waterway"];way["highway"];way["railway"];way["leisure"];way["landuse"];relation["landuse"];);out body geom;'
    shapes = json.loads(fetch('osm.json', 'https://overpass-api.de/api/interpreter', urllib.parse.urlencode({'data': q}).encode()))['elements']
    q = '''SELECT ?i ?iLabel ?c (MIN(?d) AS ?date) WHERE { SERVICE wikibase:box { ?i wdt:P625 ?c. bd:serviceParam wikibase:cornerSouthWest "Point(-2.2680 53.4650)"^^geo:wktLiteral.
      bd:serviceParam wikibase:cornerNorthEast "Point(-2.2170 53.4945)"^^geo:wktLiteral. } ?i p:P571/psv:P571 [wikibase:timeValue ?d; wikibase:timePrecision ?p]. FILTER(?p >= 9)
      SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } GROUP BY ?i ?iLabel ?c'''
    known = json.loads(fetch('wikidata_years.json', 'https://query.wikidata.org/sparql?' + urllib.parse.urlencode({'query': q, 'format': 'json'})))['results']['bindings']
    known = {k['i']['value'].split('/')[-1]: (int(k['date']['value'][:4]), k['iLabel']['value']) for k in known}

    color = Image.new('RGB', (M, M), (196, 190, 178))
    pen = ImageDraw.Draw(color)
    river, rails = Image.new('L', (M, M)), Image.new('L', (M, M))
    tags = [(s, s.get('tags', {})) for s in shapes]
    green = {'park', 'garden', 'pitch', 'grass', 'recreation_ground', 'village_green', 'meadow', 'forest', 'cemetery', 'flowerbed', 'playground'}
    wide = {'motorway': 22, 'motorway_link': 14, 'trunk': 22, 'trunk_link': 14, 'primary': 20, 'secondary': 18, 'tertiary': 16, 'unclassified': 12, 'residential': 12, 'living_street': 10, 'service': 7, 'pedestrian': 10, 'cycleway': 4, 'footway': 3, 'steps': 3}
    lines = lambda s: [r for r, _ in outlines(s) if len(r) > 1]
    for s, t in tags:
        if t.get('leisure') in green or t.get('landuse') in green:
            for ring, outer in outlines(s):
                if len(ring) > 3 and outer:
                    pen.polygon(ring, fill=(134, 158, 98) if t.get('leisure') != 'pitch' else (120, 152, 104))
    for s, t in tags:
        if t.get('railway') in ('rail', 'tram', 'light_rail') and t.get('tunnel') != 'yes':
            for r in lines(s):
                pen.line(r, fill=(150, 142, 132), width=7 if t['railway'] == 'rail' else 5)
                if t['railway'] == 'rail':
                    ImageDraw.Draw(rails).line(r, fill=1, width=24)
        if t.get('highway') in wide and t.get('tunnel') != 'yes':
            for r in lines(s):
                pen.line(r, fill=(224, 219, 208), width=wide[t['highway']], joint='curve')
    for s, t in tags:
        if t.get('natural') == 'water' or t.get('waterway') in ('river', 'canal'):
            area = t.get('natural') == 'water'
            if t.get('tunnel') in ('yes', 'culvert') or t.get('water') in ('fountain', 'reflecting_pool'):
                continue
            for r, outer in outlines(s):
                if area and len(r) > 3:
                    closed = r[0] == r[-1]
                    if closed:
                        pen.polygon(r, fill=(72, 104, 118) if outer else (196, 190, 178))
                        if 'Irwell' in t.get('name', '') or t.get('water') == 'river':
                            ImageDraw.Draw(river).polygon(r, fill=1 if outer else 0)
                elif not area and len(r) > 1:
                    pen.line(r, fill=(72, 104, 118), width=20 if t['waterway'] == 'canal' else 16, joint='curve')
                    if 'Irwell' in t.get('name', ''):
                        ImageDraw.Draw(river).line(r, fill=1, width=64, joint='curve')
    ids = Image.new('I', (N, N))
    pen = ImageDraw.Draw(ids)
    years, names = [0], ['']
    for s, t in tags:
        if 'building' not in t:
            continue
        name, item = t.get('name', ''), t.get('wikidata')
        one, two = year_of(t.get('start_date', '')), known[item][0] if item in known and item not in NOT_THE_BUILDING else None
        year = YEARS.get(name) or (max(one, two) if one and two and abs(one - two) < 13 else one or two)  # begun in one source, finished in the other
        if year and not name and item in known:
            name = known[item][1]
        rings = [r for r in outlines(s) if len(r[0]) > 3]
        if not rings or (year and year > LASER):
            continue
        years.append(year or 0)
        names.append(OLD_NAMES.get(name, name))
        for ring, outer in rings:
            pen.polygon([(x / 2, y / 2) for x, y in ring], fill=len(years) - 1 if outer else 0)
    return np.array(color), np.array(river) > 0, np.array(rails) > 0, np.array(ids), np.array(years), names


NEWER_ABOVE = {'Free Trade Hall': 33}  # the hotel of 2004 has the same outline


def code(year):
    """A year in one byte: 0 not known, 1 before 1650, 2 before 1768, then one step for each year."""
    return np.where(year == 0, 0, np.where(year <= 1650, 1, np.where(year < 1768, 2, year - 1765))).astype('uint8')


def tidy(high, ids, years, names):
    """Laser and outlines do not meet exactly. @return heights without stray cells, the outlines with the edges of high buildings, what is a building without an outline, and which cells have the year of their building"""
    count = np.arange(len(years))
    smooth = nd.median_filter(high, 3)
    high = np.where((ids > 0) | (high > 25), smooth, high)
    usual = nd.median(high, ids, count)
    usual[0] = 0
    far, near = nd.distance_transform_edt(ids == 0, return_indices=True)
    beside = ids[tuple(near)]
    ids = np.where((ids == 0) & (far <= 5) & (high > 10) & (high > 0.5 * usual[beside]), beside, ids)
    tower = (usual[ids] > 45) & (ids > 0)  # a laser goes through glass
    high = np.where(tower, nd.median_filter(nd.grey_closing(np.where(tower, high, 0), 9), 5), high)
    # a flat roof is smooth, a tree is not
    rough = nd.uniform_filter(np.abs(high - nd.median_filter(high, 5)), 9)
    flat = nd.binary_opening((ids == 0) & (high > 4) & (rough < 0.35), np.ones((7, 7)))
    flat = nd.binary_dilation(flat, iterations=3, mask=(ids == 0) & (high > 3))
    flat &= np.bincount(nd.label(flat)[0].ravel())[nd.label(flat)[0]] > 150
    flat |= (ids == 0) & (high > 30)
    own = years[ids] > 0
    for i in np.flatnonzero(years):  # a higher neighbor reaches into the outline, or stands on the same one
        box = nd.find_objects((ids == i).astype('u1'))
        if not box:
            continue
        a, b = (slice(max(0, q.start - 5), q.stop + 5) for q in box[0])
        mine, h, around = ids[a, b] == i, high[a, b], ids[a, b]
        taller = (around > 0) & ~mine & (usual[around] > usual[i] + 8)
        strays = mine & nd.binary_dilation(taller, iterations=4) & (h > usual[i] + 5)
        h[strays] = np.percentile(h[mine], 60)
        if names[i] in NEWER_ABOVE:
            own[a, b] &= ~(mine & (h > NEWER_ABOVE[names[i]]))
    return high, ids, flat, own


def save(name, a, **how):
    folder = os.path.join(KEEP, 'made') if name in ('high.png', 'when.png', 'old.png') else OUT  # only the other tools need these
    os.makedirs(folder, exist_ok=True)
    Image.fromarray(a).save(f'{folder}/{name}', **how)


def main():
    os.makedirs(OUT, exist_ok=True)
    ground, top = heights(GROUND, HALF, N, 1), heights(SURFACE, HALF, N, 1)
    cells = 2 * FAR // STEP
    high = np.clip(top - ground, 0, 255.75)
    save('ground.png', np.round(np.clip(ground, 0, 1000) * 50).astype('uint16'))  # 2 cm
    for name, what in (('farground', GROUND), ('far', SURFACE)):
        save(name + '.png', np.round(np.clip(heights(what, FAR, cells, 2), 0, 1000) * 50).astype('uint16'))
    print('ground', ground.min(), ground.max(), 'highest building', high.max())

    color, river, rails, ids, years, names = today()
    ids = np.where(ids > 0, ids, nd.grey_dilation(ids, 3))  # a wall belongs to its house
    high, ids, flat, own = tidy(high, ids, years, names)
    house = ids > 0
    print('hectares of buildings without an outline', flat.sum() / 1e4)
    yy, xx = np.mgrid[0:N, 0:N]
    away = np.hypot(xx - 1480, yy - 950)  # from the cathedral
    center = np.array(nd.center_of_mass(house, ids, np.arange(len(years))))
    center = np.nan_to_num(center, nan=0)
    dist = np.where(house, np.hypot(center[ids, 1] - 1480, center[ids, 0] - 950), away)
    dated = np.where(own, code(years)[ids], 0)
    high[(~house) & (~flat) & (high < 1.5)] = 0  # cars and fences
    save('high.png', np.round(high * 4).astype('uint16'))
    save('when.png', np.stack([np.clip(np.round(dist / 10.5), 0, 255), dated, (house | flat) * 255.0], -1).astype('uint8'), optimize=True)
    save('today.jpg', color, quality=88)
    tall = nd.maximum(np.where(own, high, 0), ids, np.arange(len(years)))
    area = np.bincount(ids.ravel(), minlength=len(years))
    listed = sorted((int(y), n, round(float(center[i, 1]) - HALF), round(HALF - float(center[i, 0])), round(float(tall[i]))) for i, (y, n) in enumerate(zip(years, names)) if y and area[i] > 30)
    with open(f'{OUT}/dated.csv', 'w', newline='') as f:
        out = csv.writer(f)
        out.writerow(('year', 'name', 'x', 'y', 'high'))
        out.writerows(listed)
    print('buildings', len(years) - 1, 'with a year', len(listed), 'named', sum(bool(l[1]) for l in listed))

    print('1848-50')
    ink, there = plan(HALF, 0.5, 18)
    numbers = sheets(ink)
    paper = paper_of(ink, numbers)
    new = houses_1850(ink, paper, numbers, rails)
    far, far_there = plan(FAR, STEP, 15)
    maps, far_maps = [None, None, np.where(there, np.clip((ink / paper - 0.45) / 0.55, 0, 1), 1)], [np.ones((cells, cells))] * 2 + [np.where(far_there, np.clip(far / 235, 0.6, 1), 1)]
    print('1809')
    places = np.loadtxt(f'{HERE}/places_1809.csv', delimiter=',', skiprows=1)
    maps[1], inside, raw, uv = old_scan('dean_1809.jpg', COMMONS + '2/23/' + urllib.parse.quote('A_Plan_of_Manchester_and_Salford,_published_by_Rand_W._Dean_1809_-_btv1b8443186z.jpg'), places, FRAME_1809, (30, 205))
    mid = houses_1809(raw, inside, river)
    print('about 1650')
    maps[0], _, _, uv = old_scan('about_1650.jpg', COMMONS + '0/0e/Map_of_manchester_circa_1650.jpg', PLACES_1650, [(27, 30), (1440, 26), (1438, 920), (26, 920)], (20, 215))
    first = houses_1650(uv, (1472, 952))
    olds = [stand(first, 5.0, 3.0), stand(mid, 7.0, 3.0), stand(new, 8.0, 3.0)]
    for n, y in enumerate((1650, 1809, 1850)):  # what still stands is measured
        still = nd.binary_dilation(house & (dated > 0) & (dated <= code(np.array(y))), np.ones((5, 5)))
        olds[n][still] = 0
    print('covered by houses, hectares:', [round(float((o > 0).sum()) / 1e4, 1) for o in olds], 'today', round(float(house.sum()) / 1e4, 1))
    save('old.png', np.stack([np.round(o * 4) for o in olds], -1).astype('uint8'), optimize=True)
    for n, y in enumerate((1650, 1809, 1850)):
        save(f'map{y}.jpg', np.round(maps[n] * 255).astype('uint8'), quality=80)
        m = far_maps[n].copy()  # the outer square shows the maps too
        a = (FAR - HALF) // STEP
        fine = np.array(Image.fromarray((maps[n] * 255).astype('uint8')).resize((N // STEP, N // STEP), Image.BOX)) / 255
        m[a:a + N // STEP, a:a + N // STEP] = fine
        far_maps[n] = m
    save('farmaps.jpg', np.round(np.stack(far_maps, -1) * 255).astype('uint8'), quality=90, subsampling=0)

    with rasterio.open(SKY) as r:
        out = np.zeros((3, cells, cells), 'uint8')
        reproject(rasterio.band(r, [1, 2, 3]), out, dst_transform=from_origin(CX - FAR, CY + FAR, STEP, STEP), dst_crs='EPSG:27700', resampling=Resampling.cubic)
    save('far.jpg', out.transpose(1, 2, 0), quality=90)
    raw = fetch('wyld.jpg', COMMONS + 'b/b7/' + urllib.parse.quote('Wyld,_William_-_Manchester_from_Kersal_Moor,_with_rustic_figures_and_goats_-_Google_Art_Project.jpg'))
    Image.open(io.BytesIO(raw)).convert('RGB').resize((2400, 1538), Image.LANCZOS).save(f'{OUT}/wyld.jpg', quality=88)
    for n in sorted(os.listdir(OUT)):
        print(n, os.path.getsize(f'{OUT}/{n}') // 1024, 'KB')


FRAME_1809 = [(860, 775), (11180, 775), (11180, 7905), (780, 7905)]
# places on the map of about 1650 that are also on the plan of 1809: east, north, x and y on the scan
PLACES_1650 = np.array([
    (383890, 398744, 732, 582),  # the church
    (383780, 398707.5, 876, 590),  # the old bridge
    (383842.5, 398935, 702, 737),  # the mouth of the Irk
    (383750, 398545, 918, 418),  # Deansgate and St Mary's Gate
    (383875, 398522.5, 815, 375),  # the west end of Market Street
    (384050, 398737.5, 585, 505),  # Toad Lane and Withy Grove
    (384042.5, 398855, 545, 640),  # Toad Lane and Long Millgate
    (383932.5, 398782.5, 655, 600),  # Fennel Street and Long Millgate
    (384120, 398665, 530, 428),  # Withy Grove and Shudehill
    (383727.5, 398766, 885, 665),  # Chapel Street and Greengate
    (383486.5, 398706.5, 1127, 682),  # Trinity chapel
    (383585, 399000, 905, 870),  # Gravel Lane and Greengate
    (383600, 398142.5, 1240, 205),  # far down Deansgate, by the scale of the map
    (384250, 398390, 545, 140)], float)  # far up Market Street, by the scale of the map

if __name__ == '__main__':
    main()
