"""Makes what the page tells about each place: src/main/resources/META-INF/resources/about.json, with its photos in about/.
The words are in about.json and passing.csv beside this program. The photos come from Wikimedia Commons, with their author and license. Only open licenses are taken.
Needs pyproj, shapely and pillow. The first argument is the folder with the downloads."""
import csv, html, io, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request, zlib
from PIL import Image
from pyproj import Transformer
from shapely.geometry import MultiPoint, Polygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, '../src/main/resources/META-INF/resources')
KEEP = os.path.join(sys.argv[1], 'about')
OPEN = re.compile(r'^(CC0|CC BY(-SA)? \d\.\d( \w\w)?|Public domain)$')
PLACES = {'extension': 'w28039097', 'cornex': 'w4947738', 'asia': 'w117741295', 'watts': 'w139262444'}  # in OpenStreetMap
IN_STORY = {'townhall', 'library', 'midland', 'freetrade', 'exchange', 'cathedral', 'rylands', 'wellington', 'warehouse1830', 'murrays'}  # these have a chapter of their own
os.makedirs(KEEP, exist_ok=True)
os.makedirs(f'{PAGE}/about', exist_ok=True)


def get(url, name):
    path = f'{KEEP}/{name}'
    if not os.path.exists(path):
        for n in range(60):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'demo-research/1.0'}), timeout=60) as r:
                    body = r.read()
                if not name.endswith('.json') or b'"query"' in body:
                    break
                wait = 15
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise
                wait = int(e.headers.get('Retry-After') or 15)
            except (urllib.error.URLError, TimeoutError):
                wait = 10
            print(name, 'waits', wait, 's', flush=True)
            time.sleep(wait)
        else:
            raise OSError(url)
        with open(path, 'wb') as f:
            f.write(body)
        time.sleep(1.5)
    with open(path, 'rb') as f:
        return f.read()


def photo(title):
    """@return the photo as the page needs it, or None if its license is not open"""
    title = unicodedata.normalize('NFC', urllib.parse.unquote(title).replace('_', ' '))
    key = f'{zlib.crc32(title.encode()):08x}'
    q = {'action': 'query', 'format': 'json', 'formatversion': 2, 'titles': 'File:' + title, 'prop': 'imageinfo', 'iiprop': 'url|size|extmetadata', 'iiurlwidth': 960}
    page = json.loads(get('https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(q), key + '.json'))['query']['pages'][0]
    if 'imageinfo' not in page:
        print('not found:', title)
        return None
    info = page['imageinfo'][0]
    told = {k: re.sub(r'\s+', ' ', html.unescape(re.sub('<[^>]+>', ' ', str(v['value'])))).strip() for k, v in info['extmetadata'].items()}
    license = told.get('LicenseShortName', '')
    if not OPEN.match(license):
        print('left out:', title, license)
        return None
    by = re.sub(r'^(Unknown author ?)+$', 'Unknown', told.get('Artist', '')) or 'Unknown'
    by = re.sub(r'^Photograph by | ?\( ?www\..*| Born in .*|^not quoted, published by .*?: ', '', {'[1]': 'See its page'}.get(by, by))
    image = Image.open(io.BytesIO(get(info.get('thumburl') or info['url'], key + '.img'))).convert('RGB')
    image.thumbnail((680, 680), Image.LANCZOS)
    image.save(f'{PAGE}/about/{key}.jpg', quality=80, optimize=True)
    name = re.sub(r'\s*\(?-? ?geograph(\.org\.uk)? ?-? ?\d+\)?', '', os.path.splitext(title)[0])
    return {'file': key + '.jpg', 'wide': image.width, 'high': image.height, 'title': name, 'by': by[:80], 'license': license, 'terms': told.get('LicenseUrl', ''), 'page': info['descriptionurl']}


def outlines():
    """@return the outline of each rebuilt building, in meters from the middle of the city"""
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    with open(f'{sys.argv[1]}/osm.json') as f:
        all = {e['type'][0] + str(e['id']): e for e in json.load(f)['elements']}

    def shape(e):
        rings = [e['geometry']] if 'geometry' in e else [m['geometry'] for m in e.get('members', []) if m.get('role') == 'outer' and m.get('geometry')]
        parts = [MultiPoint([to.transform(p['lon'], p['lat']) for p in ring]).convex_hull if len(ring) < 4 or ring[0] != ring[-1] else Polygon([to.transform(p['lon'], p['lat']) for p in ring]).buffer(0) for ring in rings]
        return unary_union(parts)
    with open(f'{HERE}/replicas.csv') as f:
        for r in csv.DictReader(f):
            found = [all[i] for i in (r['osm'] or PLACES.get(r['wall'], '')).split() if i in all]
            area = unary_union([shape(e) for e in found]).convex_hull.simplify(2) if found else None
            yield r, [[round(x - 383900, 1), round(y - 398200, 1)] for x, y in area.exterior.coords[:-1]] if area is not None and area.geom_type == 'Polygon' else None


def main():
    with open(f'{HERE}/about.json') as f:
        told = json.load(f)
    for id, a in told.items():
        a['photos'] = [p for p in map(photo, a['photos']) if p]
    with open(f'{HERE}/passing.csv') as f:
        words = {r['wall']: r for r in csv.DictReader(f)}
    with open(f'{HERE}/walls.csv') as f:
        used = {r['name'] for r in csv.DictReader(f)}
    passing, walls = [], []
    for r, outline in outlines():
        if r['wall'] not in used:
            continue
        walls.append({'title': r['building'], 'page': r['photo'], 'by': r['by'], 'license': r['license'], 'terms': r['terms']})
        if r['wall'] in IN_STORY:
            continue
        if not outline:
            print('no outline:', r['wall'])
            continue
        w = words.get(r['wall'], {})
        name = r['photo'].split('File:')[1]
        p = photo(name)
        passing.append({'id': 'by:' + r['wall'], 'name': r['building'], 'year': int(w['year']) if w.get('year') else None, 'when': w.get('when', ''), 'text': w.get('text', ''),
                        'facts': [['Architect', w['architect']]] if w.get('architect') else [], 'links': [['More on Wikipedia', 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(w['link'].replace(' ', '_'))]] if w.get('link') else [],
                        'photos': [p] if p else [], 'outline': outline})
    with open(f'{PAGE}/about.json', 'w') as f:
        json.dump({'places': told, 'passing': passing, 'walls': walls}, f, ensure_ascii=False, separators=(',', ':'))
    used = {p['file'] for a in [*told.values(), *passing] for p in a['photos']}
    for name in os.listdir(f'{PAGE}/about'):
        if name not in used:
            os.remove(f'{PAGE}/about/{name}')
    print(len(told), 'places,', len(passing), 'buildings on the way,', len(used), 'photos')


if __name__ == '__main__':
    main()
