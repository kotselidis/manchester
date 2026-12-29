"""Chooses a wall for each house of today, from tools/walls.csv: src/main/resources/data/houses.png. In a cell: the number of the wall, from 1 (7 bits), and a number for the house (6 bits).
A few buildings have a wall that was made after a photo of them. For all others it is a guess: from their material, year, use and height, if the map or the laser knows them.
Needs what tools/prepare.py needs, and the same folder for downloads as the first argument."""
import csv, json, os
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
import prepare as p

HERE = os.path.dirname(os.path.abspath(__file__))
N = p.N
WALLS = [r['name'] for r in csv.DictReader(open(os.path.join(HERE, 'walls.csv')))]
OURS = {'Manchester Town Hall': 'townhall', 'Town Hall Extension': 'extension', 'Manchester Central Library': 'library', 'Midland Hotel': 'midland', 'Radisson': 'freetrade', 'Royal Exchange': 'exchange', 'Corn Exchange': 'cornex',
        'Asia House': 'asia', 'Manchester Cathedral': 'cathedral', 'The Britannia Hotel': 'watts'}
PHOTOS = {i: r['wall'] for r in csv.DictReader(open(os.path.join(HERE, 'replicas.csv'))) for i in r['osm'].split()}  # which building of OpenStreetMap has the wall of which photo
WAREHOUSE = ['brick1', 'brick2', 'terra1', 'terra2', 'brick1', 'stone1', 'stone2']


def walls(t, high, year):
    """@return what the house may look like"""
    material, kind = t.get('building:material', ''), t.get('building', '')
    listed = 'heritage' in t or 'HE_ref' in t or 'listed_status' in t
    if material == 'glass' or (high > 60 and material not in ('brick', 'stone')):
        return ['glass1', 'glass2', 'glass2', 'metal1']
    if material == 'concrete':
        return ['sixty1', 'sixty2']
    if material == 'metal':
        return ['metal1', 'metal2']
    if material in ('stone', 'sandstone'):
        return ['stone1', 'stone2']
    if material in ('limestone', 'plaster'):
        return ['white1', 'white2']
    if year and year > 1985:
        return ['flats1', 'flats2'] if material == 'brick' else ['flats1', 'flats2', 'metal1', 'metal2', 'glass1', 'glass2']
    if year and year > 1945:
        return ['sixty1', 'sixty2', 'sixty1', 'white2']
    if year and year > 1916:
        return ['white1', 'white2']
    if high < 9 and (listed or year or kind in ('house', 'terrace', 'yes', 'pub', 'retail')):
        return ['georgian1', 'georgian2'] if high > 5.5 else ['cottage1', 'cottage2']
    if listed or year or material == 'brick' or kind == 'warehouse':
        return WAREHOUSE[:5] if material == 'brick' else WAREHOUSE
    if kind in ('apartments', 'dormitory', 'house', 'semidetached_house', 'detached', 'residential', 'hotel'):
        return ['flats1', 'flats2', 'flats1', 'flats2', 'metal1', 'brick1'] if high < 40 else ['flats2', 'metal2', 'glass1']
    if kind in ('industrial', 'garage', 'garages', 'parking', 'service'):
        return ['metal1', 'metal2'] if high < 14 else ['brick1', 'brick2']
    if high > 32:
        return ['sixty1', 'sixty2', 'glass1', 'metal2']
    return WAREHOUSE * 2 + ['sixty1', 'sixty2', 'white1', 'white2', 'glass1', 'metal1', 'metal2', 'flats1']


def main():
    r = np.random.default_rng(1889)
    high = np.asarray(Image.open(f'{p.OUT}/roofs.png')) / 4.
    late = np.asarray(Image.open(f'{p.OUT}/later.png')) / 4.
    code = np.asarray(Image.open(f'{p.OUT}/kinds.png'))[..., 1]
    out, found = np.zeros((N, N), 'uint16'), {}
    for s in json.loads(p.fetch('osm.json', ''))['elements']:
        t = s.get('tags', {})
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
        if not m.any():
            continue
        new = late[box][m].max()
        step = int(code[box][m].max())
        year = 2022 if new > 0 else step + 1765 if step > 2 else 1700 if step else p.year_of(t.get('start_date', '')) or 0
        name = PHOTOS.get(s['type'][0] + str(s['id'])) or OURS.get(t.get('name')) or OURS.get(t.get('addr:housename'))
        if name in WALLS:
            wall = name
            found[name] = found.get(name, 0) + int(m.sum())
        else:
            wall = r.choice(walls(t, max(new, float(np.median(high[box][m]))), year))
        house = int(r.integers(64)) << 7
        out[box][m] = WALLS.index(wall) + 1 | house
        if wall == 'freetrade':  # a tower of 2004 stands behind the old front
            out[box][m & (high[box] > 25)] = WALLS.index('sixty2') + 1 | house
    print('after a photo, square meters:', found)
    _, at = nd.distance_transform_edt(out == 0, return_indices=True)
    Image.fromarray(out[tuple(at)]).save(f'{p.OUT}/houses.png', optimize=True)


if __name__ == '__main__':
    main()
