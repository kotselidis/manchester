package demo.city;

import uk.ac.manchester.tornado.api.KernelContext;
import uk.ac.manchester.tornado.api.math.TornadoMath;
import uk.ac.manchester.tornado.api.types.arrays.FloatArray;
import uk.ac.manchester.tornado.api.types.arrays.IntArray;

/** Draws the city: for each pixel, what a ray from the eye meets. Houses have exact edges and measured, mapped or guessed heights. Meters, x to the east, y to the north, z above the sea. */
final class City {

    static final int WIDTH = 1600, HEIGHT = 896;
    static final int SIDE = 3000, PHOTO = 2 * SIDE, SMALL = SIDE / 8, BIG = (SIDE + 63) / 64; // cells of 1, 0.5, 8 and 64 meters
    static final int CELLS = SIDE * SIDE, PIXELS = PHOTO * PHOTO;
    static final int FAR = 1400, CELL = 8; // the land around, and its meters per cell
    static final int AROUND = 640; // cells of one meter, for each of three places outside the middle: Old Trafford, the Etihad Stadium, the university
    static final int WALLS = 64, FACTS = 16, WALL_W = 1024, WALL_H = 768, LEVELS = 5, STYLES = 24; // pictures of walls, each also in smaller sizes, behind a table with some numbers for each of them; the first are styles, the others real buildings
    static final int SHEET_W = 2400, SHEET_H = 1538; // the painting
    static final float UNIT = 10.5f; // meters per step of the distance from the cathedral
    /** Eye (0-2), right, up, ahead (3-11), focal length and how far the middle is moved down, in pixels (12, 13), how far the pixel is moved for smooth edges (14, 15), how many pictures are added up already (16), how much of the picture is the painting (17), the way the painter looks: x, y (18, 19), his focal length in pixels of the painting (20), the row of his horizon (21), the sun (22-24), how much it is night (25), the window into another time: 0 none, 1 all to the right of x, 2 a circle (26), x, y and radius in pixels (27-29), how much the houses look built and not like paper (30), how red the houses of a known year are (31), whether both times are the same as in the last picture (38), then two times: one for the picture, one for the window. */
    static final int VIEW = 80, STILL = 38, TIME = 40, OTHER = 60;
    /** In a time: how high the houses of the five plans stand (0-4), the year in steps (5), how far from the cathedral the city that is measured has come (6), how much of what came after 2020 stands (7), how much it is today around the city and in the sky (8), how much of each plan's ink is on the ground (9-13). */
    static final int YEAR = 5, REACH = 6, LATE = 7, DAY = 8, INK = 9, PLANS = 5;
    private static final float HALF = SIDE / 2f, NEVER = 1e9f, TOP = 330f; // nothing is higher than that
    private static final int GROUND = 0, DATED = 2, NOW = 3, TREE = 4, GONE = 5, NEW = 6, OLD = 10; // and one more for each later plan

    private City() {
    }

    static float clamp(float v) {
        return TornadoMath.max(0f, TornadoMath.min(1f, v));
    }

    static float mix(float a, float b, float f) {
        return a + (b - a) * f;
    }

    static float smooth(float from, float to, float v) {
        float f = clamp((v - from) / (to - from));
        return f * f * (3f - 2f * f);
    }

    static float hash(int x, int y) {
        int h = x * 374761393 + y * 668265263;
        h = (h ^ (h >>> 13)) * 1274126177;
        return ((h ^ (h >>> 16)) & 0xffff) / 65536f;
    }

    static float part(float v) {
        return v - TornadoMath.floor(v);
    }

    /** Soft hills between 0 and 1. */
    static float noise(float x, float y) {
        float bx = TornadoMath.floor(x);
        float by = TornadoMath.floor(y);
        float fx = x - bx;
        float fy = y - by;
        fx = fx * fx * (3f - 2f * fx);
        fy = fy * fy * (3f - 2f * fy);
        int ix = (int) bx;
        int iy = (int) by;
        return mix(mix(hash(ix, iy), hash(ix + 1, iy), fx), mix(hash(ix, iy + 1), hash(ix + 1, iy + 1), fx), fy);
    }

    // ---- what stands. In a thing: its height in quarter meters (10 bits), its distance from the cathedral (8), its year in steps, 0 if it is not known (8), 1 for a house (1), its look (3).
    // In an old one: the heights of the walls on the three maps, in quarter meters (8 each), and the year in steps in which something without a known year came or went (8).
    // The second part of the old ones: the height in 2002 of what is gone (10), and of what came after 2020 (10). The third: the walls on the plans of 1889 and 1955 (8 each).

    static float arrived(int thing, float reach) {
        return smooth(0f, 90f, reach - ((thing >> 10) & 255) * UNIT);
    }

    /** How far a thing of today stands. */
    static float grown(int thing, int old, float reach, float year) {
        int step = (thing >> 18) & 255;
        int came = (old >> 24) & 255;
        float is = arrived(thing, reach);
        if (step > 0) {
            is = smooth(step - TornadoMath.min(4f, step), step, year);
        } else if (came > 0 && ((thing >> 26) & 1) == 1) {
            is *= smooth(came - 1f, came, year);
        }
        return is;
    }

    static float gone(int thing, int old, float reach, float year) {
        int came = (old >> 24) & 255;
        return arrived(thing, reach) * (1f - smooth(came - 1f, came, year));
    }

    /** The highest that there can be in a cell, for looking over it quickly. */
    static void build(KernelContext ctx, FloatArray view, FloatArray ground, IntArray things, IntArray olds, FloatArray top) {
        int id = ctx.globalIdx;
        if (id < 2 * CELLS && view.get(STILL) == 0f) {
            int cell = id % CELLS;
            int t = id < CELLS ? TIME : OTHER;
            int thing = things.get(cell);
            int old = olds.get(cell);
            int more = olds.get(CELLS + cell);
            float reach = view.get(t + REACH);
            float year = view.get(t + YEAR);
            float most = (thing & 1023) * grown(thing, old, reach, year);
            most = TornadoMath.max(most, (more & 1023) * gone(thing, old, reach, year));
            most = TornadoMath.max(most, ((more >> 10) & 1023) * view.get(t + LATE));
            float then = 0f;
            int later = olds.get(2 * CELLS + cell);
            for (int k = 0; k < PLANS; k++) {
                float wall = (k < 3 ? (old >> (8 * k)) & 255 : (later >> (8 * (k - 3))) & 255) * view.get(t + k);
                then = TornadoMath.max(then, wall > 0f ? wall + 14f : 0f);
            }
            most = TornadoMath.max(most, then * (1f - arrived(thing, reach)));
            top.set(id, ground.get(cell) + 0.25f * most + 0.1f);
        }
    }

    /** The highest place in each block and right around it, for both times. */
    static void highest(KernelContext ctx, FloatArray view, FloatArray from, FloatArray to, int wide, int blocks, int size) {
        int id = ctx.globalIdx;
        if (id < 2 * blocks * blocks && view.get(STILL) == 0f) {
            int one = id % (blocks * blocks);
            int base = id < blocks * blocks ? 0 : wide * wide;
            int x = (one % blocks) * size;
            int y = (one / blocks) * size;
            float most = 0f;
            for (int j = -1; j <= size; j++) {
                for (int i = -1; i <= size; i++) {
                    int cx = TornadoMath.max(0, TornadoMath.min(wide - 1, x + i));
                    int cy = TornadoMath.max(0, TornadoMath.min(wide - 1, y + j));
                    most = TornadoMath.max(most, from.get(base + cy * wide + cx));
                }
            }
            to.set(id, most);
        }
    }

    /** @param from where the map begins @param x, y in cells, from the north-west corner */
    static float height(FloatArray map, int from, int wide, float x, float y) {
        float gx = TornadoMath.max(0f, TornadoMath.min(wide - 1.01f, x - 0.5f));
        float gy = TornadoMath.max(0f, TornadoMath.min(wide - 1.01f, y - 0.5f));
        int ix = (int) gx;
        int iy = (int) gy;
        float fx = gx - ix;
        float fy = gy - iy;
        int at = from + iy * wide + ix;
        return (map.get(at) * (1f - fx) + map.get(at + 1) * fx) * (1f - fy) + (map.get(at + wide) * (1f - fx) + map.get(at + wide + 1) * fx) * fy;
    }

    /** The same for ten bits of the cells of one meter, in quarter meters. @return meters */
    static float bits(IntArray map, int from, int shift, float x, float y) {
        float gx = TornadoMath.max(0f, TornadoMath.min(SIDE - 1.01f, x - 0.5f));
        float gy = TornadoMath.max(0f, TornadoMath.min(SIDE - 1.01f, y - 0.5f));
        int ix = (int) gx;
        int iy = (int) gy;
        float fx = gx - ix;
        float fy = gy - iy;
        int at = from + iy * SIDE + ix;
        float a = ((map.get(at) >> shift) & 1023) * (1f - fx) + ((map.get(at + 1) >> shift) & 1023) * fx;
        float b = ((map.get(at + SIDE) >> shift) & 1023) * (1f - fx) + ((map.get(at + SIDE + 1) >> shift) & 1023) * fx;
        return 0.25f * (a * (1f - fy) + b * fy);
    }

    /** How far it is to an edge, less than 0 inside, up to 8 meters. The photos are: the old maps, the map of today, the edges of the houses of 1650, 1809, 1850 and of those that are gone since 2002, the edges of today's houses, the new ones, the trees and the roads, then the edges of the houses of 1889 and 1955. Behind these: where the walls of 1955 and of today look to, and in the last photo those of 1650, 1809, 1850 and 1889. The old maps have the plan of 1889 in their highest bits, and the map of today that of 1955. */
    static float edge(IntArray photo, int from, int shift, float x, float y) {
        float gx = TornadoMath.max(0f, TornadoMath.min(PHOTO - 1.01f, 2f * x - 0.5f));
        float gy = TornadoMath.max(0f, TornadoMath.min(PHOTO - 1.01f, 2f * y - 0.5f));
        int ix = (int) gx;
        int iy = (int) gy;
        float fx = gx - ix;
        float fy = gy - iy;
        int at = from + iy * PHOTO + ix;
        float a = ((photo.get(at) >> shift) & 255) * (1f - fx) + ((photo.get(at + 1) >> shift) & 255) * fx;
        float b = ((photo.get(at + PHOTO) >> shift) & 255) * (1f - fx) + ((photo.get(at + PHOTO + 1) >> shift) & 255) * fx;
        return (a * (1f - fy) + b * fy - 128f) / 16f;
    }

    /** The same for one of the five plans. */
    static float plan(IntArray photo, int k, float x, float y) {
        return edge(photo, k < 3 ? 2 * PIXELS : 4 * PIXELS, k < 3 ? 8 * k : 8 * (k - 3), x, y);
    }

    /** At least so far away is anything that can stand in this time. */
    static float gap(FloatArray view, IntArray photo, int t, float x, float y) {
        float d = edge(photo, 3 * PIXELS, 0, x, y);
        for (int k = 0; k < PLANS; k++) {
            if (view.get(t + k) > 0f) {
                d = TornadoMath.min(d, plan(photo, k, x, y));
            }
        }
        if (view.get(t + REACH) > 0f) {
            d = TornadoMath.min(d, edge(photo, 2 * PIXELS, 24, x, y));
            d = TornadoMath.min(d, edge(photo, 3 * PIXELS, 16, x, y));
        }
        if (view.get(t + LATE) > 0f) {
            d = TornadoMath.min(d, edge(photo, 3 * PIXELS, 8, x, y));
        }
        return d;
    }

    static float pitched(float d) {
        return TornadoMath.min(3.2f, -0.8f * d);
    }

    /** How high above the ground something is in this place: the kind (see above) times 1000, and the meters. */
    static float standing(FloatArray view, IntArray things, IntArray olds, IntArray photo, int t, float x, float y) {
        int cell = TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) y)) * SIDE + TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) x));
        int thing = things.get(cell);
        int old = olds.get(cell);
        float reach = view.get(t + REACH);
        float year = view.get(t + YEAR);
        float most = 0f;
        int kind = GROUND;
        if (edge(photo, 3 * PIXELS, 0, x, y) < 0f) {
            float h = bits(things, 0, 0, x, y) * grown(thing, old, reach, year);
            if (h > most) {
                most = h;
                kind = ((thing >> 18) & 255) > 0 ? DATED : NOW;
            }
        }
        float past = 1f - arrived(thing, reach);
        if (past > 0f) {
            int later = olds.get(2 * CELLS + cell);
            for (int k = 0; k < PLANS; k++) {
                float is = view.get(t + k) * past;
                float wall = 0.25f * (k < 3 ? (old >> (8 * k)) & 255 : (later >> (8 * (k - 3))) & 255);
                if (is > 0f && wall > 0f) {
                    float d = plan(photo, k, x, y);
                    float h = (wall + pitched(d)) * is;
                    if (d < 0f && h > most && (kind != DATED || most < 1f)) {
                        most = h;
                        kind = OLD + k;
                    }
                }
            }
        }
        if (reach > 0f && (olds.get(CELLS + cell) & 1023) > 0 && edge(photo, 2 * PIXELS, 24, x, y) < 0f) {
            float h = bits(olds, CELLS, 0, x, y) * gone(thing, old, reach, year);
            if (h > most) {
                most = h;
                kind = GONE;
            }
        }
        float late = view.get(t + LATE);
        if (late > 0f && edge(photo, 3 * PIXELS, 8, x, y) < 0f) {
            float h = 0.25f * ((olds.get(CELLS + cell) >> 10) & 1023) * late;
            if (h > most) {
                most = h;
                kind = NEW;
            }
        }
        return kind * 1000f + most;
    }

    /** Whether there is a leaf or a twig. */
    static boolean leaf(IntArray things, IntArray photo, float reach, float x, float y, float up) {
        int thing = things.get(TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) y)) * SIDE + TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) x)));
        float high = bits(things, 0, 0, x, y) * arrived(thing, reach);
        float d = edge(photo, 3 * PIXELS, 16, x, y);
        float round = high * (0.55f + 0.45f * clamp(-d * 0.7f));
        boolean is = d < 0f && ((thing >> 26) & 1) == 0 && up < round && up > 0.28f * high;
        if (is) {
            float clump = hash((int) (x * 1.3f) * 31 + (int) (up * 1.3f + 40f), (int) (y * 1.3f));
            is = clump > 0.25f && hash((int) (x * 5.5f) * 31 + (int) (up * 5.5f + 40f), (int) (y * 5.5f)) > 0.45f;
        }
        return is;
    }

    /** Which of the places that are measured to the meter this is, or -1. @param x, y in cells of the land around */
    static int place(float x, float y) {
        float mx = x * CELL - FAR * CELL / 2f;
        float my = FAR * CELL / 2f - y * CELL;
        int is = -1;
        for (int k = 0; k < 3; k++) {
            if (TornadoMath.abs(mx - placeX(k)) < AROUND / 2f - 2f && TornadoMath.abs(my - placeY(k)) < AROUND / 2f - 2f) {
                is = k;
            }
        }
        return is;
    }

    static float placeX(int k) {
        return k == 0 ? -3147f : (k == 1 ? 2900f : 690f);
    }

    static float placeY(int k) {
        return k == 0 ? -1915f : (k == 1 ? 320f : -1650f);
    }

    static float insideX(int k, float x) {
        return x * CELL - FAR * CELL / 2f - placeX(k) + AROUND / 2f;
    }

    static float insideY(int k, float y) {
        return placeY(k) + AROUND / 2f - FAR * CELL / 2f + y * CELL;
    }

    /** The land around: bare in the old times, with its houses and trees today. */
    static float land(FloatArray far, float x, float y, float today) {
        int k = today > 0f ? place(x, y) : -1;
        float is = k < 0 ? height(far, FAR * FAR, FAR, x, y) : height(far, 2 * FAR * FAR + k * AROUND * AROUND, AROUND, insideX(k, x), insideY(k, y));
        return mix(height(far, 0, FAR, x, y), is, today);
    }

    /** How far it is to the edge of a block. */
    static float leave(float x, float y, float dx, float dy, float size) {
        float bx = TornadoMath.floor(x / size) * size;
        float by = TornadoMath.floor(y / size) * size;
        float tx = dx > 1e-6f ? (bx + size - x) / dx : (dx < -1e-6f ? (bx - x) / dx : NEVER);
        float ty = dy > 1e-6f ? (by + size - y) / dy : (dy < -1e-6f ? (by - y) / dy : NEVER);
        return TornadoMath.max(0f, TornadoMath.min(tx, ty)) + 0.02f;
    }

    /** @return meters until a ray is inside the inner square: 0 if it begins there, or never */
    static float enter(float ox, float oy, float dx, float dy) {
        float edge = HALF - 1.5f;
        float ax = TornadoMath.abs(dx) > 1e-6f ? dx : 1e-6f;
        float ay = TornadoMath.abs(dy) > 1e-6f ? dy : 1e-6f;
        float x1 = (-edge - ox) / ax;
        float x2 = (edge - ox) / ax;
        float y1 = (-edge - oy) / ay;
        float y2 = (edge - oy) / ay;
        float in = TornadoMath.max(TornadoMath.min(x1, x2), TornadoMath.min(y1, y2));
        float out = TornadoMath.min(TornadoMath.max(x1, x2), TornadoMath.max(y1, y2));
        return out <= TornadoMath.max(0f, in) ? NEVER : TornadoMath.max(0f, in);
    }

    /** Whether something is in a place. @param d how far away anything is */
    static boolean solid(FloatArray view, FloatArray ground, IntArray things, IntArray olds, IntArray photo, int t, float d, float x, float y, float z) {
        float floor = height(ground, 0, SIDE, x, y);
        boolean is = z <= floor;
        if (!is && d < 0f) {
            float all = standing(view, things, olds, photo, t, x, y);
            is = z - floor <= all - 1000f * (int) (all / 1000f);
            if (!is && view.get(t + REACH) > 0f) {
                is = leaf(things, photo, view.get(t + REACH), x, y, z - floor);
            }
        }
        return is;
    }

    /** Follows a ray over the inner square. @param fine how much a step may grow per meter of distance @param to how far to look @return meters to what it meets, or minus the meters to where it leaves the square */
    static float march(FloatArray view, FloatArray small, FloatArray big, FloatArray ground, IntArray things, IntArray olds, IntArray photo, int t0, float ox, float oy, float oz, float dx, float dy, float dz, float from, float to, float fine) {
        int smalls = t0 == TIME ? 0 : SMALL * SMALL;
        int bigs = t0 == TIME ? 0 : BIG * BIG;
        float x0 = ox + HALF;
        float y0 = HALF - oy;
        float ey = -dy;
        float flat = TornadoMath.max(0.05f, TornadoMath.sqrt(dx * dx + dy * dy));
        float t = from;
        float last = from;
        float found = 0f;
        int state = 0;
        for (int i = 0; i < 700 && state == 0; i++) {
            float x = x0 + t * dx;
            float y = y0 + t * ey;
            float z = oz + t * dz;
            if (x < 1f || y < 1f || x > SIDE - 1f || y > SIDE - 1f || (z > TOP && dz >= 0f) || t > to) {
                state = 2;
            } else {
                float out = leave(x, y, dx, ey, 64f);
                float low = TornadoMath.min(z, z + out * dz);
                if (low > big.get(bigs + ((int) y / 64) * BIG + (int) x / 64)) {
                    t += out;
                    last = t;
                } else {
                    out = leave(x, y, dx, ey, 8f);
                    low = TornadoMath.min(z, z + out * dz);
                    if (low > small.get(smalls + ((int) y / 8) * SMALL + (int) x / 8)) {
                        t += out;
                        last = t;
                    } else {
                        float d = gap(view, photo, t0, x, y);
                        if (solid(view, ground, things, olds, photo, t0, d, x, y, z)) {
                            state = 1;
                        } else {
                            last = t;
                            float step = d > 0f ? TornadoMath.max(0.15f, d) / flat : 0.35f;
                            if (dz < 0f) {
                                step = TornadoMath.min(step, (z - height(ground, 0, SIDE, x, y)) / (0.3f * flat - dz) + 0.05f);
                            }
                            t += TornadoMath.max(step, fine * t);
                        }
                    }
                }
            }
        }
        if (state == 1) {
            float a = last;
            float b = t;
            for (int k = 0; k < 6; k++) {
                float m = 0.5f * (a + b);
                float x = x0 + m * dx;
                float y = y0 + m * ey;
                if (solid(view, ground, things, olds, photo, t0, gap(view, photo, t0, x, y), x, y, oz + m * dz)) {
                    b = m;
                } else {
                    a = m;
                }
            }
            found = b;
        } else {
            found = -t;
        }
        return found;
    }

    /** Follows a ray over the land around. @param to where it stops looking @return meters, or minus one if it meets nothing */
    static float beyond(FloatArray far, float ox, float oy, float oz, float dx, float dy, float dz, float from, float to, float today) {
        float half = FAR * CELL / 2f;
        float x0 = (ox + half) / CELL;
        float y0 = (half - oy) / CELL;
        float t = from;
        float last = from;
        float found = -1f;
        int state = 0;
        for (int i = 0; i < 1100 && state == 0; i++) {
            float x = x0 + t * dx / CELL;
            float y = y0 - t * dy / CELL;
            float z = oz + t * dz;
            if (t > to || x < 1f || y < 1f || x > FAR - 1f || y > FAR - 1f || (z > TOP && dz >= 0f)) {
                state = 2;
            } else if (z <= land(far, x, y, today)) {
                state = 1;
            } else {
                last = t;
                float step = TornadoMath.max(TornadoMath.max(5f, 0.004f * t), 0.5f * (z - TOP));
                if (today > 0f && z < 200f && place(x, y) >= 0) {
                    step = TornadoMath.max(TornadoMath.max(0.9f, 0.001f * t), z - 112f); // nothing there is higher
                }
                t += step;
            }
        }
        if (state == 1) {
            float a = last;
            float b = t;
            for (int k = 0; k < 7; k++) {
                float m = 0.5f * (a + b);
                if (oz + m * dz <= land(far, x0 + m * dx / CELL, y0 - m * dy / CELL, today)) {
                    b = m;
                } else {
                    a = m;
                }
            }
            found = b;
        }
        return found;
    }

    /** One color of a picture, as light. @param from where it begins @param shift 16 for red, 8 for green, 0 for blue */
    static float photo(IntArray map, int from, int wide, float x, float y, int shift) {
        float v = shade(map, from, wide, wide, x, y, shift);
        return v * v;
    }

    static float shade(IntArray map, int from, int wide, int tall, float x, float y, int shift) {
        float gx = TornadoMath.max(0f, TornadoMath.min(wide - 1.01f, x - 0.5f));
        float gy = TornadoMath.max(0f, TornadoMath.min(tall - 1.01f, y - 0.5f));
        int ix = (int) gx;
        int iy = (int) gy;
        float fx = gx - ix;
        float fy = gy - iy;
        int at = from + iy * wide + ix;
        float a = ((map.get(at) >> shift) & 255) * (1f - fx) + ((map.get(at + 1) >> shift) & 255) * fx;
        float b = ((map.get(at + wide) >> shift) & 255) * (1f - fx) + ((map.get(at + wide + 1) >> shift) & 255) * fx;
        return (a * (1f - fy) + b * fy) / 255f;
    }

    /** How white the old plans are there. The first three are in the colors of the first map, 1889 above them, 1955 above the colors of the second map. */
    static float maps(FloatArray view, int t, IntArray map, int wide, int later, float x, float y) {
        float white = 0f;
        float all = 0f;
        for (int k = 0; k < 3 + later; k++) {
            float is = view.get(t + INK + k);
            if (is > 0f) {
                float one = shade(map, k == 4 ? wide * wide : 0, wide, wide, x, y, k < 3 ? 16 - 8 * k : 24);
                white += is * (k == 2 ? one * one * one : (k > 2 ? one * one : one)); // some are printed in fine lines
                all += is;
            }
        }
        return all > 0f ? white + 1f - all : 1f;
    }

    static int pack(float r, float g, float b, float extra) {
        return (int) (255f * TornadoMath.sqrt(clamp(r))) << 16 | (int) (255f * TornadoMath.sqrt(clamp(g))) << 8 | (int) (255f * TornadoMath.sqrt(clamp(b))) | (int) (127f * clamp(extra)) << 24;
    }

    static float open(int color, int shift) {
        float v = ((color >> shift) & 255) / 255f;
        return v * v;
    }

    /** A line of a width in a pattern, soft where the pixels are large. */
    static float band(float v, float from, float to, float soft) {
        return clamp((v - from) / soft + 0.5f) * clamp((to - v) / soft + 0.5f);
    }

    /** A wall without windows, of bricks. @param u meters along the wall @param v meters above the ground @param plot a number for the house @param pixel meters of a pixel */
    static int blank(float u, float v, float plot, float pixel) {
        float tone = (0.78f + 0.44f * plot) * (0.80f + 0.30f * noise(u * 0.35f, v * 0.25f + plot * 50f));
        float r = 0.30f * tone;
        float g = 0.150f * tone;
        float b = 0.105f * tone;
        float near = 1f - smooth(0.012f, 0.045f, pixel);
        if (near > 0f) { // bricks of 22 by 7 cm
            float row = v / 0.075f;
            float along = u / 0.225f + 0.5f * part(TornadoMath.floor(row) * 0.5f);
            float joint = 1f - band(part(row), 0.1f, 0.9f, 0.12f) * band(part(along), 0.04f, 0.96f, 0.05f);
            float one = 0.8f + 0.4f * hash((int) TornadoMath.floor(along), (int) TornadoMath.floor(row));
            r = mix(r, mix(r * one, 0.22f, joint * 0.7f), near);
            g = mix(g, mix(g * one, 0.19f, joint * 0.7f), near);
            b = mix(b, mix(b * one, 0.16f, joint * 0.7f), near);
        }
        return pack(r, g, b, 0f);
    }

    /** All four numbers of a place in a picture of a wall. @param from where it begins */
    static int tap(IntArray walls, int from, int wide, int tall, float x, float y) {
        float gx = TornadoMath.max(0f, TornadoMath.min(wide - 1.01f, x * wide - 0.5f));
        float gy = TornadoMath.max(0f, TornadoMath.min(tall - 1.01f, y * tall - 0.5f));
        int ix = (int) gx;
        int iy = (int) gy;
        float fx = gx - ix;
        float fy = gy - iy;
        int at = from + iy * wide + ix;
        int a = walls.get(at);
        int b = walls.get(at + 1);
        int c = walls.get(at + wide);
        int d = walls.get(at + wide + 1);
        int all = 0;
        for (int shift = 0; shift < 32; shift += 8) {
            float up = ((a >> shift) & 255) * (1f - fx) + ((b >> shift) & 255) * fx;
            float down = ((c >> shift) & 255) * (1f - fx) + ((d >> shift) & 255) * fx;
            all |= (int) (up * (1f - fy) + down * fy + 0.5f) << shift;
        }
        return all;
    }

    /** Which wall a house of an old plan may have had: timber in 1650, later bricks, black from the smoke, and mills. @param q a number for the house */
    static int oldWall(int plan, float high, float q) {
        int two = q > 0.5f ? 1 : 0;
        int six = (int) (part(q * 7.7f) * 5.99f);
        int is = 6 + two;
        if (plan == 0) {
            is = 20 + two;
        } else if (high < 6.3f) {
            is = 2 + two;
        } else if (high > 11.5f && plan < 3) {
            is = 12 + two;
        } else if (high > 11.5f && plan == 3) {
            is = six < 2 ? 12 + six : (six < 4 ? six - 2 : 12 + six);
        } else if (high > 11.5f) {
            is = six < 2 ? six : 14 + six;
        }
        return is;
    }

    /** What is in one place of a wall. Its picture has the ground floor, some storeys that repeat, and the crown. @param k which wall @param u meters along it @param v meters above the ground @param high how high the wall is @param fits whether the storeys may be stretched so that a whole number fits @return the color, and behind it how much light falls through at night */
    static int skin(IntArray walls, int k, float u, float v, float high, float pixel, boolean fits) {
        float wide = walls.get(k * FACTS) / 1000f;
        float base = walls.get(k * FACTS + 1) / 1000f;
        float floor = walls.get(k * FACTS + 2) / 1000f;
        float crown = walls.get(k * FACTS + 3) / 1000f;
        float many = walls.get(k * FACTS + 4);
        float all = base + many * floor + crown;
        float size = 1f;
        if (fits) {
            float floors = TornadoMath.max(0f, TornadoMath.floor((high - base - crown) / floor + 0.5f));
            size = TornadoMath.max(0.75f, TornadoMath.min(1.3f, high / (base + floors * floor + crown)));
        }
        float w = v / size;
        float top = high / size;
        float y = w;
        if (top > base + crown && w > top - crown) {
            y = all - TornadoMath.max(0f, top - w);
        } else if (w > base) {
            float m = (w - base) / floor;
            y = base + (m - many * TornadoMath.floor(m / many)) * floor;
        }
        float px = part(u / wide);
        float py = 1f - y / all;
        float level = TornadoMath.max(0f, TornadoMath.min(LEVELS - 1.01f, TornadoMath.log(TornadoMath.max(1f, pixel * TornadoMath.max(WALL_W / wide, WALL_H / all))) * 1.4427f));
        int l = (int) level;
        int from = WALLS * FACTS + k * wallSize();
        for (int i = 0; i < l; i++) {
            from += (WALL_W >> i) * (WALL_H >> i);
        }
        int a = tap(walls, from, WALL_W >> l, WALL_H >> l, px, py);
        int b = tap(walls, from + (WALL_W >> l) * (WALL_H >> l), WALL_W >> (l + 1), WALL_H >> (l + 1), px, py);
        float f = level - l;
        int is = 0;
        for (int shift = 0; shift < 32; shift += 8) {
            is |= (int) (((a >> shift) & 255) * (1f - f) + ((b >> shift) & 255) * f + 0.5f) << shift;
        }
        return is;
    }

    /** Numbers of one wall in all its sizes. */
    static int wallSize() {
        return WALL_W * WALL_H * 341 / 256;
    }

    /** Which windows have light at night. */
    static float lit(IntArray walls, int k, float u, float v, float plot) {
        float base = walls.get(k * FACTS + 1) / 1000f;
        float bay = walls.get(k * FACTS) / 1000f / walls.get(k * FACTS + 5);
        int story = v < base ? 0 : 1 + (int) ((v - base) / (walls.get(k * FACTS + 2) / 1000f));
        float h = hash((int) TornadoMath.floor(u / bay) + (int) (plot * 9999f), story);
        return h > (story == 0 ? 0.35f : 0.58f) ? 0.45f + 0.55f * part(h * 17f) : 0f;
    }

    static void draw(KernelContext ctx, FloatArray view, FloatArray small, FloatArray big, FloatArray ground, IntArray things, IntArray olds, IntArray photo, IntArray walls, FloatArray far, IntArray farPhoto, IntArray sheet, FloatArray light, FloatArray depth) {
        int id = ctx.globalIdx;
        if (id < WIDTH * HEIGHT) {
            float ox = view.get(0);
            float oy = view.get(1);
            float oz = view.get(2);
            float focal = view.get(12);
            float px = id % WIDTH + 0.5f + view.get(14);
            float py = id / WIDTH + 0.5f + view.get(15);
            float sx = (px - WIDTH / 2f) / focal;
            float sy = (HEIGHT / 2f + view.get(13) - py) / focal;
            float dx = view.get(9) + sx * view.get(3) + sy * view.get(6);
            float dy = view.get(10) + sx * view.get(4) + sy * view.get(7);
            float dz = view.get(11) + sx * view.get(5) + sy * view.get(8);
            float one = 1f / TornadoMath.sqrt(dx * dx + dy * dy + dz * dz);
            dx *= one;
            dy *= one;
            dz *= one;
            float ahead = one;
            float lx = view.get(22);
            float ly = view.get(23);
            float lz = view.get(24);
            float night = view.get(25);
            float built = view.get(30);

            // the window into another time
            int lens = (int) view.get(26);
            float rim = 1e6f;
            if (lens == 1) {
                rim = view.get(27) - px;
            } else if (lens == 2) {
                rim = TornadoMath.sqrt((px - view.get(27)) * (px - view.get(27)) + (py - view.get(28)) * (py - view.get(28))) - view.get(29);
            }
            int t0 = lens > 0 && rim < 0f ? OTHER : TIME;
            float reach = view.get(t0 + REACH);
            float day = view.get(t0 + DAY);
            float lights = view.get(t0 + YEAR) > 174.5f && view.get(t0 + YEAR) < 180.2f ? 0f : 1f; // all windows and streets were dark in the war

            float allR = 0f;
            float allG = 0f;
            float allB = 0f;
            float share = 1f; // of what the next ray sees
            float first = 0f;
            float way = 0f; // so far the ray has come
            for (int bounce = 0; bounce < 2 && share > 0.015f; bounce++) {
                // over the land around until the inner square, over that, and over the land behind it
                float in = enter(ox, oy, dx, dy);
                int near = 0;
                float t = in > 0f ? beyond(far, ox, oy, oz, dx, dy, dz, 1f, in, day) : -1f;
                if (t < 0f && in < NEVER) {
                    t = march(view, small, big, ground, things, olds, photo, t0, ox, oy, oz, dx, dy, dz, in + (in > 0f ? 0.5f : 0.02f), NEVER, bounce == 0 ? 0.0006f : 0.004f);
                    near = 1;
                    if (t <= 0f) {
                        near = 0;
                        t = beyond(far, ox, oy, oz, dx, dy, dz, TornadoMath.max(1f, -t), NEVER, day);
                    }
                }

                // the sky: paper, the smoke of the mills, or the blue of today with its clouds, or the night
                float up = clamp(dz * 2.2f);
                float smoke = built * (1f - day);
                float hazeR = mix(mix(0.74f, 0.50f, smoke), 0.60f, day);
                float hazeG = mix(mix(0.66f, 0.45f, smoke), 0.68f, day);
                float hazeB = mix(mix(0.52f, 0.37f, smoke), 0.76f, day);
                float r = mix(hazeR, mix(mix(0.60f, 0.36f, smoke), 0.13f, day), up);
                float g = mix(hazeG, mix(mix(0.54f, 0.36f, smoke), 0.29f, day), up);
                float b = mix(hazeB, mix(mix(0.44f, 0.36f, smoke), 0.60f, day), up);
                if (dz > 0.01f) {
                    float cx = dx / (dz + 0.12f);
                    float cy = dy / (dz + 0.12f);
                    float cloud = 0.5f * noise(cx * 1.3f + 7f, cy * 1.3f) + 0.27f * noise(cx * 3.1f, cy * 3.1f + 3f) + 0.15f * noise(cx * 7f + 5f, cy * 7f) + 0.08f * noise(cx * 15f, cy * 15f);
                    float is = smooth(0.42f, 0.72f, cloud) * TornadoMath.max(day, built) * smooth(0.01f, 0.15f, dz);
                    float white = mix(0.42f, 0.88f, day) * (0.75f + 0.5f * smooth(0.75f, 0.45f, cloud));
                    r = mix(r, white, is * 0.8f);
                    g = mix(g, white * 0.99f, is * 0.8f);
                    b = mix(b, white * mix(0.86f, 1f, day), is * 0.8f);
                }
                float toward = TornadoMath.max(0f, dx * lx + dy * ly + dz * lz);
                float glow = TornadoMath.pow(toward, 24f) * 0.35f * TornadoMath.max(built, day);
                r += glow;
                g += glow * 0.85f;
                b += glow * 0.6f;
                if (night > 0f) { // after sunset the west still glows
                    float west = TornadoMath.exp(-TornadoMath.max(0f, dz) * 6f) * (0.5f - 0.5f * dx);
                    float star = dz > 0.1f && hash((int) (dx / (dz + 0.3f) * 400f) + 9000, (int) (dy / (dz + 0.3f) * 400f) + 9000) > 0.9985f ? 0.5f : 0f;
                    float dark = 0.05f + 0.35f * r;
                    r = mix(r, 0.020f + 0.55f * west * dark + 0.05f * dark + star, night);
                    g = mix(g, 0.030f + 0.27f * west * dark + 0.07f * dark + star, night);
                    b = mix(b, 0.075f + 0.19f * west * dark + 0.12f * dark + star, night);
                    hazeR = mix(hazeR, 0.16f, night);
                    hazeG = mix(hazeG, 0.12f, night);
                    hazeB = mix(hazeB, 0.14f, night);
                }

                float mirror = 0f;
                float nx = 0f;
                float ny = 0f;
                float nz = 1f;
                if (t > 0f) {
                    float x = ox + t * dx;
                    float y = oy + t * dy;
                    float z = oz + t * dz;
                    float pixel = (way + t) / focal;
                    float now = day; // how much of today is here
                    float real = TornadoMath.max(built, day);
                    float white = 1f;
                    float shine = 0f; // its own light
                    int kind = GROUND;
                    float floor = z;
                    float wallish = 0f;
                    if (near == 1) {
                        // a little inside, one knows what it is
                        float cx = x + HALF;
                        float cy = HALF - y;
                        float ix = cx + dx * 0.12f;
                        float iy = cy - dy * 0.12f;
                        float all = standing(view, things, olds, photo, t0, ix, iy);
                        kind = (int) (all / 1000f);
                        float high = all - 1000f * kind;
                        floor = height(ground, 0, SIDE, cx, cy);
                        int cell = TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) iy)) * SIDE + TornadoMath.max(0, TornadoMath.min(SIDE - 1, (int) ix));
                        int thing = things.get(cell);
                        int old = olds.get(cell);
                        now = arrived(thing, reach);
                        if (kind == NOW || kind == DATED || kind == NEW || kind == GONE) {
                            now = TornadoMath.max(now, kind == DATED ? 0f : 1f);
                        }
                        float above = z - floor;
                        if (kind != GROUND && above > high + 0.6f) {
                            kind = TREE;
                        }
                        if (kind == GROUND && above > 0.4f) {
                            kind = TREE;
                        }
                        real = TornadoMath.max(built, now);
                        white = maps(view, t0, photo, PHOTO, 2, 2f * cx, 2f * cy);
                        float mr = photo(photo, PIXELS, PHOTO, 2f * cx, 2f * cy, 16);
                        float mg = photo(photo, PIXELS, PHOTO, 2f * cx, 2f * cy, 8);
                        float mb = photo(photo, PIXELS, PHOTO, 2f * cx, 2f * cy, 0);
                        if (kind == GROUND) {
                            float e = TornadoMath.max(0.7f, pixel);
                            nx = (height(ground, 0, SIDE, cx - e, cy) - height(ground, 0, SIDE, cx + e, cy)) / (2f * e);
                            ny = (height(ground, 0, SIDE, cx, cy + e) - height(ground, 0, SIDE, cx, cy - e)) / (2f * e);
                            one = 1f / TornadoMath.sqrt(1f + nx * nx + ny * ny);
                            nx *= one;
                            ny *= one;
                            nz = one;
                            float grain = 0.85f + 0.3f * noise(x * 1.7f + 5000f, y * 1.7f + 5000f);
                            float fine = 1f - smooth(0.01f, 0.05f, pixel);
                            float water = smooth(0.03f, 0.09f, mb - mr);
                            float green = smooth(0.02f, 0.07f, mg - mb) * smooth(0.02f, 0.05f, mg - mr);
                            float road = edge(photo, 3 * PIXELS, 24, cx, cy);
                            float curb = TornadoMath.max(0.04f, pixel);
                            // today: asphalt, curbs, yellow lines, slabs of stone
                            float is = clamp(0.5f - road / curb);
                            float slab = 1f - fine * 0.35f * (1f - band(part((x + 5000f) / 0.6f), 0.03f, 0.97f, 0.05f) * band(part((y + 5000f) / 0.6f), 0.03f, 0.97f, 0.05f));
                            float stone = 0.30f * slab * grain * (0.9f + 0.2f * hash((int) ((x + 5000f) / 0.6f), (int) ((y + 5000f) / 0.6f)) * fine);
                            float tr = mix(stone, mr * 0.55f, 0.25f);
                            float tg = mix(stone * 0.97f, mg * 0.55f, 0.25f);
                            float tb = mix(stone * 0.90f, mb * 0.55f, 0.25f);
                            float tar = 0.085f * grain * (1f + 0.5f * fine * (hash((int) ((x + 5000f) * 40f), (int) ((y + 5000f) * 40f)) - 0.5f));
                            tr = mix(tr, tar, is);
                            tg = mix(tg, tar, is);
                            tb = mix(tb, tar * 1.05f, is);
                            float line = TornadoMath.max(band(road, -0.38f, -0.28f, curb), band(road, -0.62f, -0.52f, curb)) * (1f - smooth(0.05f, 0.2f, pixel));
                            tr = mix(tr, 0.55f, line * 0.8f);
                            tg = mix(tg, 0.40f, line * 0.8f);
                            tb = mix(tb, 0.05f, line * 0.8f);
                            float rand = band(road, 0f, 0.16f, curb);
                            tr = mix(tr, 0.36f, rand);
                            tg = mix(tg, 0.35f, rand);
                            tb = mix(tb, 0.32f, rand);
                            float grass = (0.7f + 0.6f * noise(x * 6f + 9000f, y * 6f + 9000f)) * grain;
                            tr = mix(tr, 0.085f * grass, green);
                            tg = mix(tg, 0.135f * grass, green);
                            tb = mix(tb, 0.035f * grass, green);
                            // 1850: small paving stones, with the ink of the map
                            float row = TornadoMath.floor((y + 5000f) / 0.13f);
                            float sett = (x + 5000f) / 0.21f + 0.5f * part(row * 0.5f);
                            float joint = band(part(sett), 0.07f, 0.93f, 0.1f) * band(part((y + 5000f) / 0.13f), 0.1f, 0.9f, 0.14f);
                            float pave = mix(1f, (0.45f + 0.55f * joint) * (0.8f + 0.4f * hash((int) sett, (int) row)), fine);
                            float mud = 0.25f * grain * pave * (0.45f + 0.55f * white);
                            float pr = mix(0.035f, 0.80f, white);
                            float pg = mix(0.026f, 0.72f, white);
                            float pb = mix(0.020f, 0.55f, white);
                            pr = mix(pr, mud * 1.05f, built);
                            pg = mix(pg, mud * 0.96f, built);
                            pb = mix(pb, mud * 0.82f, built);
                            float wet = water * TornadoMath.max(now, built);
                            r = mix(mix(pr, tr, now), 0.025f, wet);
                            g = mix(mix(pg, tg, now), 0.040f, wet);
                            b = mix(mix(pb, tb, now), 0.042f, wet);
                            float puddle = smooth(0.45f, 0.75f, noise(x * 0.23f + 700f, y * 0.23f + 700f)) * (1f - green);
                            mirror = wet * 0.75f + (1f - wet) * real * night * (0.12f + 0.45f * puddle);
                            if (wet > 0.3f) {
                                nx = 0.02f * (noise(x * 1.1f, y * 2.3f) - 0.5f);
                                ny = 0.02f * (noise(x * 2.1f + 40f, y * 1.3f) - 0.5f);
                                nz = 1f;
                            }
                            shine = lights * night * real * 0.05f * clamp(1.2f - 0.12f * edge(photo, 3 * PIXELS, 0, cx, cy));
                        } else if (kind == TREE) {
                            float tone = hash((int) (x * 2.2f) + 9000, (int) (y * 2.2f) + 9000);
                            r = 0.13f + 0.07f * tone;
                            g = 0.15f + 0.08f * tone;
                            b = 0.065f;
                            nx = lx * 0.6f + 0.4f * (hash((int) (x * 2.2f) + 77, (int) (z * 2.2f)) - 0.5f);
                            ny = ly * 0.6f;
                            nz = 0.75f;
                        } else {
                            boolean then = kind >= OLD;
                            int plan = kind - OLD;
                            float d = then ? plan(photo, plan, cx, cy) : edge(photo, kind == GONE ? 2 * PIXELS : 3 * PIXELS, kind == GONE ? 24 : (kind == NEW ? 8 : 0), cx, cy);
                            // the direction of the nearest wall
                            int at = TornadoMath.max(0, TornadoMath.min(PHOTO - 1, (int) (2f * cy))) * PHOTO + TornadoMath.max(0, TornadoMath.min(PHOTO - 1, (int) (2f * cx)));
                            int turn = then && plan < 4 ? photo.get(5 * PIXELS + at) >> (8 * plan) : photo.get(4 * PIXELS + at) >> (then ? 16 : 24);
                            float angle = (turn & 255) * 0.0245436926f;
                            float gx = TornadoMath.cos(angle);
                            float gy = TornadoMath.sin(angle);
                            float inner = then ? plan(photo, plan, ix, iy) : 0f;
                            float eaves = then ? high - pitched(inner) : high;
                            boolean upright = d > -0.45f && above < eaves + 0.05f;
                            if (!then && !upright) {
                                float ax = bits(things, 0, 0, cx - 1f, cy) - bits(things, 0, 0, cx + 1f, cy);
                                float ay = bits(things, 0, 0, cx, cy + 1f) - bits(things, 0, 0, cx, cy - 1f);
                                float fall = TornadoMath.sqrt(ax * ax + ay * ay);
                                if (fall > 4.6f) { // too steep for a roof: a wall that stands above the roof before it
                                    upright = true;
                                    float along = (ax * gx + ay * gy) / fall; // these walls have the directions of the outer ones
                                    float across = (ay * gx - ax * gy) / fall;
                                    boolean same = TornadoMath.abs(along) > TornadoMath.abs(across);
                                    float to = (same ? along : across) < 0f ? -1f : 1f;
                                    float bx = same ? gx * to : -gy * to;
                                    gy = same ? gy * to : gx * to;
                                    gx = bx;
                                    eaves = TornadoMath.max(high, bits(things, 0, 0, cx - 1.6f * gx, cy + 1.6f * gy));
                                }
                            }
                            boolean between = then && !upright && above < high - 0.9f; // a wall that stands above the house next to it
                            if (between) {
                                boolean along = TornadoMath.abs(dx) > TornadoMath.abs(dy);
                                gx = along ? (dx > 0f ? -1f : 1f) : 0f;
                                gy = along ? 0f : (dy > 0f ? -1f : 1f);
                            }
                            int look = (thing >> 27) & 7;
                            int house = (olds.get(CELLS + cell) >> 20) & 4095;
                            float plot = then ? part((plan < 3 ? (old >> (8 * plan)) & 255 : (olds.get(2 * CELLS + cell) >> (8 * (plan - 3))) & 255) * 0.37f + 0.11f) : (house >> 6) / 64f;
                            int skin = then ? oldWall(plan, eaves, plot) : TornadoMath.max(0, (house & 63) - 1);
                            if (kind == GONE) {
                                skin = plot > 0.5f ? 14 : 1;
                            }
                            float lr;
                            float lg;
                            float lb;
                            if (upright || between) {
                                nx = gx;
                                ny = gy;
                                nz = 0f;
                                wallish = 1f;
                                float u = -x * gy + y * gx + 5000f;
                                float v = TornadoMath.max(0f, above);
                                float facing = TornadoMath.abs(dx * gx + dy * gy);
                                int color = between ? blank(u, v, plot, pixel) : skin(walls, skin, u, v, eaves, pixel * (0.6f + 0.4f / TornadoMath.max(0.15f, facing)), then);
                                float tone = between ? 1f : 0.64f * (0.84f + 0.3f * plot) * (then && plan > 0 ? 0.85f : 1f);
                                tone *= 1f + (1f - smooth(0.006f, 0.03f, pixel)) * 0.35f * (noise(u * 47f, v * 47f) - 0.5f); // stone and brick are rough
                                lr = open(color, 16) * tone;
                                lg = open(color, 8) * tone;
                                lb = open(color, 0) * tone;
                                float pane = between ? 0f : ((color >> 24) & 255) / 255f;
                                mirror = pane * real * (0.06f + 0.7f * TornadoMath.pow(1f - facing, 3f)) * (1f - smooth(0.4f, 1.6f, pixel));
                                shine = between ? 0f : pane * lit(walls, skin, u, v, plot) * night * 0.9f * lights;
                            } else {
                                if (then) {
                                    float slope = high - eaves > 3.1f ? 0f : 0.8f;
                                    one = 1f / TornadoMath.sqrt(1f + slope * slope);
                                    nx = gx * slope * one;
                                    ny = gy * slope * one;
                                    nz = one;
                                } else {
                                    float hx = (bits(things, 0, 0, cx - 1f, cy) - bits(things, 0, 0, cx + 1f, cy)) / 2f;
                                    float hy = (bits(things, 0, 0, cx, cy + 1f) - bits(things, 0, 0, cx, cy - 1f)) / 2f;
                                    one = 1f / TornadoMath.sqrt(1f + TornadoMath.min(4f, hx * hx + hy * hy));
                                    nx = TornadoMath.max(-1.4f, TornadoMath.min(1.4f, hx)) * one;
                                    ny = TornadoMath.max(-1.4f, TornadoMath.min(1.4f, hy)) * one;
                                    nz = one;
                                }
                                float tone = 0.75f + 0.5f * plot;
                                float slate = then ? 0.115f : (look == 3 || look == 4 || look == 7 ? 0.22f : 0.12f);
                                if (nz > 0.96f) { // flat: gravel and felt
                                    tone *= 0.8f + 0.4f * noise(x * 0.6f + 3000f, y * 0.6f + 3000f) + 0.25f * (1f - smooth(0.03f, 0.15f, pixel)) * (noise(x * 9f + 3000f, y * 9f + 3000f) - 0.5f);
                                } else { // slates in rows
                                    float row = z / 0.16f;
                                    float close = 1f - smooth(0.03f, 0.12f, pixel);
                                    int one2 = (int) ((x * ny - y * nx) / TornadoMath.sqrt(nx * nx + ny * ny + 0.0001f) / 0.3f + 9000f + 0.5f * part(TornadoMath.floor(row) * 0.5f));
                                    tone *= 1f + close * (0.5f * (hash(one2, (int) row + 500) - 0.5f) - 0.35f * (1f - smooth(0.05f, 0.25f, part(row))));
                                    tone *= 0.85f + 0.3f * noise(x * 0.4f + 3000f, y * 0.4f + 3000f);
                                }
                                lr = slate * tone;
                                lg = slate * tone * 0.98f;
                                lb = slate * tone * (then ? 1.08f : 0.98f);
                            }
                            if (then && built < 1f) { // the paper of the map, a little browner
                                float ink = mix(white, 1f, wallish * 0.8f);
                                r = mix(mix(0.035f, 0.80f, ink) * 0.86f, lr, built);
                                g = mix(mix(0.026f, 0.72f, ink) * 0.68f, lg, built);
                                b = mix(mix(0.020f, 0.55f, ink) * 0.52f, lb, built);
                            } else {
                                r = lr;
                                g = lg;
                                b = lb;
                            }
                            if (kind == DATED) { // brick red
                                float red = view.get(31) * (1f - 0.92f * built);
                                r = mix(r, mix(0.60f, 0.52f, wallish), red);
                                g = mix(g, mix(0.155f, 0.115f, wallish), red);
                                b = mix(b, mix(0.085f, 0.060f, wallish), red);
                            }
                        }
                    } else {
                        float cx = (x + FAR * CELL / 2f) / CELL;
                        float cy = (FAR * CELL / 2f - y) / CELL;
                        int place = day > 0f ? place(cx, cy) : -1;
                        float e = place < 0 ? 1f : 2.5f / CELL;
                        nx = (land(far, cx - e, cy, day) - land(far, cx + e, cy, day)) / (2f * CELL * e);
                        ny = (land(far, cx, cy + e, day) - land(far, cx, cy - e, day)) / (2f * CELL * e);
                        one = 1f / TornadoMath.sqrt(1f + nx * nx + ny * ny);
                        nx *= one;
                        ny *= one;
                        nz = one;
                        white = mix(1f, maps(view, t0, farPhoto, FAR, 0, cx, cy), 0.3f);
                        float paper = mix(1f, 0.3f, built);
                        r = mix(mix(0.035f, 0.80f, white) * paper, photo(farPhoto, FAR * FAR, FAR, cx, cy, 16) * 0.8f + 0.09f, day);
                        g = mix(mix(0.026f, 0.72f, white) * paper, photo(farPhoto, FAR * FAR, FAR, cx, cy, 8) * 0.8f + 0.095f, day);
                        b = mix(mix(0.020f, 0.55f, white) * paper, photo(farPhoto, FAR * FAR, FAR, cx, cy, 0) * 0.8f + 0.075f, day);
                        shine = night * day * (hash((int) (cx * 3f), (int) (cy * 3f)) > 0.93f ? 0.35f : 0.01f);
                        if (place >= 0) {
                            int from = 2 * FAR * FAR + place * AROUND * AROUND;
                            float ax = insideX(place, cx);
                            float ay = insideY(place, cy);
                            float steep = smooth(0.75f, 0.45f, nz) * (place == 2 ? 1f : 0.6f);
                            r = mix(r, mix(photo(farPhoto, from, AROUND, ax, ay, 16) * 1.1f, place == 2 ? 0.30f : 0.42f, steep), day);
                            g = mix(g, mix(photo(farPhoto, from, AROUND, ax, ay, 8) * 1.1f, place == 2 ? 0.19f : 0.42f, steep), day);
                            b = mix(b, mix(photo(farPhoto, from, AROUND, ax, ay, 0) * 1.1f, place == 2 ? 0.14f : 0.43f, steep), day);
                            shine = night * day * steep * (hash((int) (ax / 3f), (int) (ay / 3f)) > 0.6f ? 0.5f : 0.02f);
                            if (nx * lx + ny * ly + nz * lz > 0f && beyond(far, x + nx, y + ny, z + nz, lx, ly, lz, 1f, 150f, day) > 0f) {
                                nx = 0f; // in the shadow
                                ny = 0f;
                                nz = 0f;
                            }
                        }
                    }
                    float sun = TornadoMath.max(0f, nx * lx + ny * ly + nz * lz);
                    if (near == 1 && sun > 0f && night < 0.95f) {
                        float lift = 0.08f + 0.0008f * (way + t);
                        if (march(view, small, big, ground, things, olds, photo, t0, x + nx * lift, y + ny * lift, z + nz * lift + 0.02f, lx, ly, lz, 0.05f, 900f, 0.006f) > 0f) {
                            sun = 0f;
                        }
                    }
                    // close to walls less of the sky is seen
                    float dim = 1f;
                    if (near == 1 && kind != TREE) {
                        float away = kind == GROUND ? TornadoMath.max(0f, gap(view, photo, t0, x + HALF, HALF - y)) : (wallish > 0f ? 2.5f + 0.8f * (z - floor) : 8f);
                        dim = 0.55f + 0.45f * clamp(away / 7f);
                    }
                    float gloom = mix(1f, 0.85f, smokeOf(built, now)); // little sun comes through the smoke
                    sun *= 1.35f * gloom * (1f - night);
                    float sky = (0.6f + 0.4f * nz) * dim * (nx * nx + ny * ny + nz * nz < 0.1f ? 1.5f : 1f);
                    r *= mix(0.40f * sky + 0.80f * sun, 0.36f * sky + 1.45f * sun, real);
                    g *= mix(0.39f * sky + 0.78f * sun, 0.41f * sky + 1.33f * sun, real);
                    b *= mix(0.41f * sky + 0.72f * sun, 0.52f * sky + 1.12f * sun, real);
                    float lamp = lights * night * real * 1.1f * TornadoMath.exp(-TornadoMath.max(0f, z - floor) / 7f) * (near == 1 ? 1f : 0f);
                    float dusk = mix(1f, 0.30f, night);
                    r = r * dusk * mix(1f, 0.75f, night) + r * lamp * 1.0f + shine;
                    g = g * dusk * mix(1f, 0.90f, night) + g * lamp * 0.62f + shine * 0.62f;
                    b = b * dusk * mix(1f, 1.35f, night) + b * lamp * 0.30f + shine * 0.27f;
                    float clear = mix(mix(9000f, 12000f, day), mix(2600f, 9000f, day), built);
                    float haze = 1f - TornadoMath.exp(-(way + t) / clear);
                    r = mix(r, hazeR, haze);
                    g = mix(g, hazeG, haze);
                    b = mix(b, hazeB, haze);
                    if (bounce == 0) {
                        first = 1f / (t * ahead);
                    }
                }
                float keep = share * (1f - mirror);
                allR += keep * r;
                allG += keep * g;
                allB += keep * b;
                share *= mirror;
                if (share > 0.015f) {
                    float back = 2f * (dx * nx + dy * ny + dz * nz);
                    ox += t * dx + nx * 0.06f;
                    oy += t * dy + ny * 0.06f;
                    oz += t * dz + nz * 0.06f;
                    dx -= back * nx;
                    dy -= back * ny;
                    dz -= back * nz;
                    way += t;
                }
            }

            float painted = view.get(17);
            if (painted > 0f) {
                float ax = view.get(18);
                float ay = view.get(19);
                dx = view.get(9) + sx * view.get(3) + sy * view.get(6);
                dy = view.get(10) + sx * view.get(4) + sy * view.get(7);
                dz = view.get(11) + sx * view.get(5) + sy * view.get(8);
                float toward = dx * ax + dy * ay;
                if (toward > 0.01f) {
                    float u = SHEET_W / 2f + view.get(20) * (dx * ay - dy * ax) / toward;
                    float v = view.get(21) - view.get(20) * dz / toward;
                    if (u > 0f && v > 0f && u < SHEET_W && v < SHEET_H) {
                        float pr = shade(sheet, 0, SHEET_W, SHEET_H, u, v, 16);
                        float pg = shade(sheet, 0, SHEET_W, SHEET_H, u, v, 8);
                        float pb = shade(sheet, 0, SHEET_W, SHEET_H, u, v, 0);
                        allR = mix(allR, pr * pr, painted);
                        allG = mix(allG, pg * pg, painted);
                        allB = mix(allB, pb * pb, painted);
                    }
                }
            }
            if (lens > 0) {
                float edge = band(rim, -2f, 2f, 1.5f);
                allR = mix(allR, 1f, edge);
                allG = mix(allG, 0.95f, edge);
                allB = mix(allB, 0.85f, edge);
                first = edge > 0f ? -1f : first;
            }
            light.set(3 * id, allR);
            light.set(3 * id + 1, allG);
            light.set(3 * id + 2, allB);
            depth.set(id, first);
        }
    }

    static float smokeOf(float built, float now) {
        return built * (1f - now);
    }

    /** Draws the edges in ink, adds up the pictures while nothing moves, and makes them ready for the page. */
    static void develop(KernelContext ctx, FloatArray view, FloatArray light, FloatArray depth, FloatArray sum, IntArray picture) {
        int id = ctx.globalIdx;
        if (id < WIDTH * HEIGHT) {
            int x = id % WIDTH;
            int y = id / WIDTH;
            float line = 0f;
            float d = depth.get(id);
            if (x > 0 && y > 0 && x < WIDTH - 1 && y < HEIGHT - 1) {
                float a = depth.get(id - 1);
                float b = depth.get(id + 1);
                float c = depth.get(id - WIDTH);
                float e = depth.get(id + WIDTH);
                if (TornadoMath.min(d, TornadoMath.min(TornadoMath.min(a, b), TornadoMath.min(c, e))) >= 0f) {
                    float bend = TornadoMath.max(TornadoMath.abs(a + b - 2f * d), TornadoMath.abs(c + e - 2f * d));
                    line = clamp((bend / TornadoMath.max(d, 1e-5f) - 0.006f) * 90f) * mix(0.60f, 0.22f, view.get(TIME + DAY)) * (1f - view.get(17)) * (1f - 0.85f * view.get(30));
                }
            }
            float many = view.get(16);
            float edge = 1f - 0.24f * TornadoMath.pow((x - WIDTH / 2f) * (x - WIDTH / 2f) / (WIDTH * WIDTH / 4f) * 0.6f + (y - HEIGHT / 2f) * (y - HEIGHT / 2f) / (HEIGHT * HEIGHT / 4f) * 0.4f, 1.5f);
            int color = 0xff000000;
            for (int k = 0; k < 3; k++) {
                float v = TornadoMath.min(4f, light.get(3 * id + k)) * (1f - line);
                float before = many > 0f ? sum.get(3 * id + k) : 0f;
                v = (before * many + v) / (many + 1f);
                sum.set(3 * id + k, v);
                v = v * edge;
                v = v < 0.6f ? v : 0.6f + 0.4f * (1f - TornadoMath.exp(-(v - 0.6f) / 0.4f)); // very bright things keep a little detail
                int c = (int) (255f * TornadoMath.sqrt(clamp(v)) + 0.5f);
                color |= c << (8 * k);
            }
            picture.set(id, color);
        }
    }
}
