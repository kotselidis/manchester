"""Finds ways through the streets that are free of houses, some at two times: src/main/resources/data/rides.json. Run it after century.py."""
import heapq, json, math, os
import numpy as np
from PIL import Image
from scipy import ndimage as nd

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../src/main/resources/data')
HALF, STEP = 1500, 2
RIDES = {  # when they are driven, and places in meters east and north of the middle
    'deansgate_1850': ('old', [(-275, 40), (-385, -215), (-440, -430)]),
    'ancoats_1850': ('old', [(765, 470), (1020, 262)]),
    'portland': ('both', [(585, 50), (420, -135), (250, -310)]),
    'peter': ('both', [(-15, -297), (-355, -222)]),
    'deansgate': ('now', [(-120, 440), (-215, 250), (-300, 60), (-385, -200), (-440, -430)]),
    'heart': ('now', [(60, -40), (-75, -75), (-90, -200), (-20, -290), (100, -230)])}
now, old = (np.array(Image.open(f'{OUT}/edges_{n}.png')).astype('f4') for n in ('now', 'old'))
nears = {'now': np.minimum(now[..., 0], now[..., 1]), 'old': np.minimum(old[..., 2], now[..., 0] * 0 + 255)}
then = np.array(Image.open(f'{OUT}/edges_then.png').convert('RGB'))[..., 0].astype('f4')  # 1889
nears['both'] = np.minimum(nears['now'], np.minimum(nears['old'], then))
road = (now[..., 3] - 128) / 16
ground = np.array(Image.open(f'{OUT}/ground.png')) / 50.
WATER = (np.array(Image.open(f'{OUT}/today.jpg')).astype(int) * [-1, 0, 1]).sum(-1) > 22
WATER = nd.binary_opening(WATER, np.ones((7, 7)))


def cell(x, y):
    return int((HALF - y) / STEP), int((x + HALF) / STEP)


k = 2 * STEP
n = road.shape[0] // k
lane = np.clip(road.reshape(n, k, n, k).min((1, 3)), 0, 8)


def way(a, b, cost):
    best, came, line = {a: 0}, {}, [(0, a)]
    while line:
        _, c = heapq.heappop(line)
        if c == b:
            break
        for i, j in ((0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            d = (c[0] + i, c[1] + j)
            if not (0 <= d[0] < n and 0 <= d[1] < n):
                continue
            new = best[c] + cost[d] * math.hypot(i, j)
            if new < best.get(d, 1e18):
                best[d], came[d] = new, c
                heapq.heappush(line, (new + math.hypot(d[0] - b[0], d[1] - b[1]) * 1.2, d))
    out = [b]
    while out[-1] != a:
        out.append(came[out[-1]])
    return out[::-1]


rides = {}
for name, (when, stops) in RIDES.items():
    near = np.where(WATER, -1, (nears[when] - 128) / 16)
    free = near.reshape(n, k, n, k).min((1, 3))
    cost = 1 + 8 / np.maximum(free + 0.5, 0.3) + (0 if when == 'old' else 0.3 * lane) + np.where(free < 0.6, 90, 0)
    spots = []
    for q in stops:  # the best place near to it
        i, j = cell(*q)
        w = 14
        box = cost[i - w:i + w + 1, j - w:j + w + 1] + 0.12 * np.hypot(*np.mgrid[-w:w + 1, -w:w + 1])
        a, b = np.unravel_index(box.argmin(), box.shape)
        spots.append((i + a - w, j + b - w))
    cells = [c for a, b in zip(spots, spots[1:]) for c in way(a, b, cost)[:-1]]
    p = np.array([(j * STEP + STEP / 2 - HALF, HALF - i * STEP - STEP / 2) for i, j in cells], float)
    p = np.stack([nd.gaussian_filter1d(p[:, i], 4, mode='nearest') for i in (0, 1)], 1)
    far = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    s = np.arange(0, far[-1], 1.0)
    p = np.stack([np.interp(s, far, p[:, i]) for i in (0, 1)], 1)
    at = (2 * (HALF - p[:, 1])).astype(int), (2 * (p[:, 0] + HALF)).astype(int)
    z = nd.gaussian_filter1d(ground[at[0] // 2, at[1] // 2], 6, mode='nearest')
    gap = near[at]
    print(name, round(far[-1]), 'm, closest to a house', gap.min(), 'below 1 m at', [tuple(q.round().astype(int)) for q in p[gap < 1][::15]])
    rides[name] = [[round(float(v), 2) for v in q] for q in np.column_stack([p, z])]
json.dump(rides, open(f'{OUT}/rides.json', 'w'), separators=(',', ':'))
