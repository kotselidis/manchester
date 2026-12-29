"""Makes data/walls/NAME_deep.png: how far each place of a wall stands out, from black for the glass to white for ledges and pillars. This is an estimate: tools/Facade.java makes it from the picture of the wall with these words:
Turn this photo into a depth map of the same facade, with exactly the same layout. Smooth grayscale only, no colors, no texture, no light and shadow. Near surfaces are white, far surfaces are black. Window ledges, cornices and pillars that stick out are white, the flat wall is light gray, the window glass set back in the wall is black.
Where it takes a window for a wall, the picture of the lights at night helps. The first argument is the folder with its pictures, NAME.png, 1024 x 768."""
import csv, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd

WALLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../src/main/resources/data/walls')
for r in csv.DictReader(open(f'{WALLS}/walls.csv')):
    path = f"{sys.argv[1]}/{r['name']}.png"
    if not os.path.exists(path):
        print('no', path)
        continue
    a = np.asarray(Image.open(path).convert('L').resize((640, 480), Image.LANCZOS)).astype('f4') / 255
    lit = np.asarray(Image.open(f"{WALLS}/{r['name']}_night.jpg").convert('L').resize((640, 480), Image.LANCZOS)).astype('f4') / 255
    glass = a < 0.25
    glass |= nd.binary_opening(lit > 0.45, iterations=1)
    panes = nd.binary_closing(np.pad(glass, 8), np.ones((7, 7)))[8:-8, 8:-8]  # the thin bars between the panes
    a = np.clip(a, 0.35, 1)  # doors and shadows
    a = np.where(panes, np.where(glass, 0.0, 0.10), a)
    a = nd.gaussian_filter(a, 0.6)
    print(r['name'], round(float(panes.mean()), 2))
    Image.fromarray((a * 255 + 0.5).astype('u1')).save(f"{WALLS}/{r['name']}_deep.png")
