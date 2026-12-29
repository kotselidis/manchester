"""Cuts the painted walls into regular storeys: src/main/resources/data/walls. For each wall there is a picture of 1280 x 960 with the ground floor below, then some storeys that can be repeated, then the crown,
and a second one that tells where its windows shine at night. walls.csv tells where these are in the painted pictures, and how many meters they are wide and high; that is a guess.
The first argument is the folder with the pictures of tools/Facade.java: s_NAME.png by day and n_NAME.png at night."""
import csv, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '../src/main/resources/data/walls')
W, H = 1280, 960
PAINTED = {'townhall': 'townhall_15', 'extension': 'extension_03', 'library': 'library_08', 'midland': 'midland_00', 'freetrade': 'freetrade_02', 'exchange': 'exchange_24', 'cornex': 'cornex_04', 'asia': 'asia_00', 'cathedral': 'cathedral_22', 'watts': 'watts_00'}  # after photos
os.makedirs(OUT, exist_ok=True)
table = open(f'{OUT}/walls.csv', 'w')
print('name,width,base,floor,crown,floors,bays', file=table)
for r in csv.DictReader(open(os.path.join(HERE, 'walls.csv'))):
    lines = [int(r['ground'])] + [int(f) for f in r['floors'].split()] + [int(r['top'])]
    n = len(lines) - 3
    base, floor, crown = float(r['base']), float(r['floor']), float(r['crown'])
    ends = [0, base] + [base + floor * (i + 1) for i in range(n)] + [base + floor * n + crown]
    ends = [H - round(e / ends[-1] * H) for e in ends]
    print(r['name'], r['width'], base, floor, crown, n, r['bays'], sep=',', file=table)
    for kind in 'sn':
        path = f"{sys.argv[1]}/{kind}_{PAINTED.get(r['name'], r['name'])}.png"
        if not os.path.exists(path):
            print('no', path)
            continue
        image, out = Image.open(path).convert('RGB'), Image.new('RGB', (W, H))
        size = image.width / 1024  # the numbers in the table are for pictures 1024 wide
        for i in range(len(lines) - 1):
            tall = ends[i] - ends[i + 1]
            out.paste(image.resize((W, tall), Image.LANCZOS, (int(r['left']) * size, lines[i + 1] * size, int(r['right']) * size, lines[i] * size)), (0, ends[i + 1]))
        if kind == 's':
            if r['name'] in ('cathedral', 'stann'):  # their stone came out too pink
                a = np.asarray(out).astype('f4')
                out = Image.fromarray((np.clip(a.mean(2, keepdims=True) * 0.65 + a * 0.35, 0, 255) * (0.92, 0.84, 0.74)).astype('u1'))
            out.save(f"{OUT}/{r['name']}.jpg", quality=88)
        else:
            a = np.asarray(out).astype('f4')
            lit = np.clip((a.max(2) - 45) / 170, 0, 1)
            Image.fromarray((lit * 255).astype('u1')).resize((W // 2, H // 2), Image.BOX).save(f"{OUT}/{r['name']}_night.jpg", quality=80)
