"""Measures three places outside the middle of the city to the meter, Old Trafford, the Etihad Stadium and the old buildings of the university: around.png and around_top.png, the ground and what stands on it, and around.jpg with its colors in half meters, all in src/main/resources/data. shapes.py makes houses of it.
Needs what tools/prepare.py needs, and the same folder for downloads as the first argument."""
import io, json, urllib.parse, zipfile
import numpy as np, rasterio
from PIL import Image, ImageDraw
from pyproj import Transformer
import prepare as p

SIDE = 640
PLACES = {'trafford': (-3147, -1915), 'etihad': (2900, 320), 'university': (690, -1650)}  # meters from the middle; City.java knows them too


def measured(product, x, y):
    """@return the heights around a place that lies in one tile of 5 km"""
    west, north = p.CX + x - SIDE // 2, p.CY + y + SIDE // 2
    tile = f'SJ{west // 5000 * 5 % 100:02d}{(north - 1) // 5000 * 5 % 100:02d}'
    files = zipfile.ZipFile(io.BytesIO(p.fetch(f'lidar/{product}_1_{tile}.zip', f'{p.SURVEY}{product}/2022/1/{tile}')))
    with rasterio.MemoryFile(files.read(next(f for f in files.namelist() if f.lower().endswith('.tif')))) as f, f.open() as r:
        col, row = round(west - r.bounds.left), round(r.bounds.top - north)
        return r.read(1, window=((row, row + SIDE), (col, col + SIDE))).astype('f4')


def shapes(name, x, y):
    to = Transformer.from_crs(27700, 4326, always_xy=True)
    h = SIDE // 2 + 40
    a, b = to.transform(p.CX + x - h, p.CY + y - h), to.transform(p.CX + x + h, p.CY + y + h)
    box = f'{a[1]:.6f},{a[0]:.6f},{b[1]:.6f},{b[0]:.6f}'
    q = f'[out:json][timeout:60];(way["building"]({box});relation["building"]({box});way["leisure"~"pitch|park|garden|track"]({box});way["landuse"~"grass|forest|railway"]({box});way["natural"~"water|wood|scrub"]({box});way["waterway"]({box});way["highway"]({box});way["railway"~"rail|tram|light_rail"]({box}););out geom;'
    return json.loads(p.fetch(f'around_{name}.json', 'https://overpass-api.de/api/interpreter', urllib.parse.urlencode({'data': q}).encode()))['elements']


def main():
    back = Transformer.from_crs(4326, 27700, always_xy=True)
    heights, tops, colors = [], [], []
    for name, (x, y) in PLACES.items():
        ground, top = measured(p.GROUND, x, y), measured(p.SURFACE, x, y)
        print(name, ground.min(), ground.max(), (top - ground).max())
        heights.append(ground)
        tops.append(np.maximum(0, top - ground))
        n = 4
        image = Image.new('RGB', (SIDE * n, SIDE * n), (118, 116, 112))
        draw = ImageDraw.Draw(image)
        found = shapes(name, x, y)

        def line(points):
            e, no = back.transform([g['lon'] for g in points], [g['lat'] for g in points])
            return [((a - p.CX - x + SIDE / 2) * n, (SIDE / 2 - (b - p.CY - y)) * n) for a, b in zip(e, no)]

        def order(s):
            t = s.get('tags', {})
            return 0 if 'landuse' in t or t.get('leisure') in ('park', 'garden') else 1 if 'natural' in t or 'waterway' in t else 2 if 'highway' in t or 'railway' in t else 3 if 'leisure' in t else 4

        for s in sorted(found, key=order):
            t = s.get('tags', {})
            parts = [s['geometry']] if 'geometry' in s else [m['geometry'] for m in s.get('members', []) if m.get('role') == 'outer' and 'geometry' in m]
            for g in parts:
                l, k = line(g), order(s)
                if k == 2:
                    wide = {'motorway': 11, 'trunk': 12, 'primary': 11, 'secondary': 9, 'tertiary': 8, 'residential': 7, 'service': 4}.get(t.get('highway'), 2.5)
                    draw.line(l, fill=(72, 73, 76) if wide > 3 else (150, 146, 138), width=int(wide * n))
                elif t.get('waterway'):
                    draw.line(l, fill=(52, 66, 72), width=10 * n)
                elif len(l) > 2:
                    draw.polygon(l, fill=(52, 66, 72) if t.get('natural') == 'water' else (74, 124, 48) if t.get('leisure') == 'pitch' else (84, 108, 58) if k < 4 else (152, 150, 147))
        colors.append(image.resize((2 * SIDE, 2 * SIDE), Image.LANCZOS))
    Image.fromarray((np.vstack(heights) * 50).round().astype(np.uint16)).save(f'{p.OUT}/around.png')
    Image.fromarray((np.vstack(tops) * 4).round().astype(np.uint16)).save(f'{p.OUT}/around_top.png')
    all = Image.new('RGB', (2 * SIDE, 6 * SIDE))
    for i, c in enumerate(colors):
        all.paste(c, (0, 2 * i * SIDE))
    all.save(f'{p.OUT}/around.jpg', quality=90)


if __name__ == '__main__':
    main()
