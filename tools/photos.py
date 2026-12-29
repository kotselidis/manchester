"""Finds photos of the real streets on Panoramax and Wikimedia Commons, with their place, direction, license and author: src/main/resources/META-INF/resources/photos.
Needs pyproj and pillow. Downloads are kept in the folder given as the first argument."""
import html, io, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request, zlib
from PIL import Image
from pyproj import Transformer

KEEP = os.path.join(sys.argv[1], 'photos')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../src/main/resources/META-INF/resources/photos')
CX, CY, REACH = 383900, 398200, 1350
API = 'https://commons.wikimedia.org/w/api.php'
os.makedirs(KEEP, exist_ok=True)


def get(url, name):
    """@return the bytes, from the folder if they are there already"""
    path = f'{KEEP}/{name}'
    if not os.path.exists(path):
        for n in range(8):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'demo-research/1.0'}), timeout=60) as r:
                    body = r.read()
                break
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise
                wait = int(e.headers.get('Retry-After') or 5 * (n + 1))
                print(name, e.code, 'waits', wait, 's', flush=True)
                time.sleep(wait)
            except (urllib.error.URLError, TimeoutError) as e:
                print(name, e, flush=True)
                time.sleep(5)
        else:
            raise OSError(url)
        with open(path, 'wb') as f:
            f.write(body)
        time.sleep(4 if name.startswith('full_') else 1)
    with open(path, 'rb') as f:
        return f.read()


def ask(name, **q):
    for n in range(40):
        a = json.loads(get(API + '?' + urllib.parse.urlencode({'action': 'query', 'format': 'json', 'formatversion': 2, **q}), name + '.json'))
        if 'query' in a:
            return a['query']
        os.remove(f'{KEEP}/{name}.json')
        print(name, a['error']['code'], flush=True)
        time.sleep(15)  # the server is busy
    raise OSError(name)


def commons():
    """@return the pictures on Wikimedia Commons that were taken in the city and come from Geograph, four for each place: these know their direction"""
    to = Transformer.from_crs(27700, 4326, always_xy=True)
    ids, many = set(), {}

    def look(x, y, size):
        lon, lat = to.transform(CX + x, CY + y)
        name = f'near{x}_{y}' + ('' if size == 400 else f'_{size}')
        hits = ask(name, list='geosearch', gscoord=f'{lat:.6f}|{lon:.6f}', gsradius=max(10, round(size * 0.712)), gslimit=500, gsnamespace=6)['geosearch']
        for h in hits:
            spot = round(h['lat'] / 0.0006), round(h['lon'] / 0.001)  # about 66 meters
            if 'geograph.org.uk' in h['title'] and not NOT_A_STREET.search(h['title']) and h['pageid'] not in ids and many.get(spot, 0) < 4:
                ids.add(h['pageid'])
                many[spot] = many.get(spot, 0) + 1
        if len(hits) == 500 and size > 50:  # there are more
            for a, b in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
                look(x + a * size // 4, y + b * size // 4, size // 2)

    for x in range(-1200, 1201, 400):
        for y in range(-1200, 1201, 400):
            look(x, y, 400)
    ids, pages = sorted(ids), []
    print(len(ids), 'pictures on Commons', flush=True)
    for i in range(0, len(ids), 50):
        pages += ask(f'about{zlib.crc32(str(ids[i:i + 50]).encode())}', pageids='|'.join(map(str, ids[i:i + 50])), prop='imageinfo|revisions', iiprop='url|size|mime|extmetadata', iiurlwidth=960,
                     iiextmetadatafilter='LicenseShortName|LicenseUrl|Artist|DateTimeOriginal|ImageDescription|Categories|Restrictions', rvprop='content', rvslots='main')['pages']
    return pages


DIRECTIONS = {n: k * 22.5 for k, n in enumerate('N NNE NE ENE E ESE SE SSE S SSW SW WSW W WNW NW NNW'.split())}
NOT_A_STREET = re.compile(r'interior|inside|museum|plaque|sign\b|detail|locomotive|engine|painting|statue|portrait|people of|aerial|bench mark|benchmark|window|ceiling|exhibition|concert|festival|parade|protest|platform|railway station|train|aircraft|graffiti|drain|manhole|post ?box|datestone|sculpture|memorial|flower|bird|menu|food|map of', re.I)
OPEN = re.compile(r'^(CC BY(-SA)? [\d.]+|CC0|Public domain|OGL)', re.I)


def plain(text):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', text))).strip()


def chosen(pages):
    """@return the photos of streets with an exact place and a direction"""
    to = Transformer.from_crs(4326, 27700, always_xy=True)
    out = []
    for p in pages:
        info = p.get('imageinfo', [{}])[0]
        meta = {k: v['value'] for k, v in info.get('extmetadata', {}).items()}
        text = p['revisions'][0]['slots']['main']['content'] if 'revisions' in p else ''
        where = re.search(r'\{\{\s*(?:Location|Location dec|Camera location)\s*\|([^}]*)\}\}', text, re.I)
        year = re.search(r'\b(1[89]\d\d|20\d\d)\b', meta.get('DateTimeOriginal', ''))
        if not where or not year or info.get('mime') != 'image/jpeg' or info['width'] < 1.1 * info['height'] or info['width'] < 600 or not OPEN.match(meta.get('LicenseShortName', '')):
            continue
        way = re.search(r'heading[:=]\s*([A-Z]+|\d+(?:\.\d+)?)', where[1], re.I)
        spot = re.match(r'\s*(-?\d+\.\d+)\s*\|\s*(-?\d+\.\d+)', where[1])
        grid = re.search(r'osgb36\(\w\w(\d+)\)', where[1])
        if not way or not spot or (grid and len(grid[1]) < 8):
            continue
        yaw = DIRECTIONS.get(way[1].upper(), None) if way[1].isalpha() else float(way[1])
        title = re.sub(r' - geograph\.org\.uk.*|\.jpe?g$', '', p['title'].removeprefix('File:'), flags=re.I)
        if yaw is None or NOT_A_STREET.search(title + ' ' + meta.get('Categories', '')):
            continue
        x, y = to.transform(float(spot[2]), float(spot[1]))
        x, y = x - CX, y - CY
        if abs(x) > REACH or abs(y) > REACH:
            continue
        out.append({'file': f"{p['pageid']}.jpg", 'x': round(x, 1), 'y': round(y, 1), 'yaw': yaw, 'year': int(year[0]), 'by': plain(meta.get('Artist', ''))[:60], 'license': meta['LicenseShortName'],
                    'terms': meta.get('LicenseUrl', '').replace('http:', 'https:'), 'page': info['descriptionurl'], 'title': title, 'from': info['thumburl'] if 'thumburl' in info else info['url']})
    return out


def panoramax():
    """@return the street photos of Panoramax, a free map of photos that anyone can add to; faces and number plates are blurred there"""
    to, back = Transformer.from_crs(4326, 27700, always_xy=True), Transformer.from_crs(27700, 4326, always_xy=True)
    (w, s), (e, n) = back.transform(CX - REACH, CY - REACH), back.transform(CX + REACH, CY + REACH)
    out = []
    for f in json.loads(get(f'https://api.panoramax.xyz/api/search?bbox={w:.5f},{s:.5f},{e:.5f},{n:.5f}&limit=1000', 'panoramax.json'))['features']:
        p, links = f['properties'], {k['rel']: k['href'] for k in f['links']}
        wide = (p.get('pers:interior_orientation') or {}).get('field_of_view')
        if 'view:azimuth' not in p or not wide or wide > 120 or p.get('license') != 'CC-BY-SA-4.0':
            continue
        x, y = to.transform(*f['geometry']['coordinates'])
        out.append({'file': f"{f['id'][:13]}.jpg", 'x': round(x - CX, 1), 'y': round(y - CY, 1), 'yaw': p['view:azimuth'], 'wide': wide, 'year': int(p['datetime'][:4]), 'by': (f.get('providers') or [{'name': 'Panoramax contributor'}])[-1]['name'], 'license': 'CC BY-SA 4.0',
                    'terms': 'https://creativecommons.org/licenses/by-sa/4.0/', 'page': f"https://api.panoramax.xyz/?focus=pic&pic={f['id']}", 'title': 'Street photo on Panoramax', 'from': f['assets']['sd']['href']})
    return out


def spread(some):
    """@return those that are at least 9 meters apart or look another way, the newest first"""
    out = []
    for p in sorted(some, key=lambda p: -p['year']):
        if all(math.hypot(p['x'] - q['x'], p['y'] - q['y']) > 9 or abs((p['yaw'] - q['yaw'] + 180) % 360 - 180) > 50 for q in out):
            out.append(p)
    return out


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    some = spread(panoramax() + ([] if 'panoramax' in sys.argv else chosen(commons())))
    done = []
    for p in some:
        if 'kept' in sys.argv and not os.path.exists(f"{KEEP}/full_{p['file']}"):  # only what is here already
            continue
        try:
            image = Image.open(io.BytesIO(get(p.pop('from'), 'full_' + p['file']))).convert('RGB')
        except OSError as e:
            print(p['page'], e)
            continue
        image.thumbnail((960, 960))
        image.save(f"{OUT}/{p['file']}", quality=78)
        p['shape'] = round(image.width / image.height, 3)
        done.append(p)
    json.dump(done, open(f'{OUT}/photos.json', 'w'), ensure_ascii=False, indent=0)
    print(len(done), 'photos')
