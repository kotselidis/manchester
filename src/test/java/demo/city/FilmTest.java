package demo.city;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class FilmTest {

    private final Film film = new Film();

    @Test
    void itGoesFrom1650ToTodayCalmly() {
        assertEquals(0, film.at(0).time());
        assertEquals(Time.END, film.at(film.takes()).time());
        double turn = 0, zoom = 0, move = 0;
        for (double s = 0; s < film.takes(); s += 0.05) {
            var a = film.at(s);
            var b = film.at(s + 0.05);
            assertTrue(b.time() >= a.time(), "time goes on at " + s);
            if (film.cuts(s) != film.cuts(s + 0.05)) {
                continue; // here one picture fades into another
            }
            double[] from = a.look().eye(), to = b.look().eye();
            double away = Math.max(20, Math.min(a.look().away(), b.look().away()));
            double turns = 20 * Math.abs(Math.IEEEremainder(b.look().yaw() - a.look().yaw(), 360)), zooms = 20 * Math.abs(Math.log(b.look().away() / a.look().away())), moves = 20 * Math.hypot(to[0] - from[0], to[1] - from[1]) / away;
            assertTrue(turns < 15 && zooms < 0.5 && moves < 0.7, "not calm at %.2f: %.1f degrees, %.2f nearer, %.2f of the picture in a second".formatted(s, turns, zooms, moves));
            turn = Math.max(turn, turns);
            zoom = Math.max(zoom, zooms);
            move = Math.max(move, moves);
        }
        System.out.printf("after all: at most %.1f degrees, %.2f nearer, %.2f of the picture in a second, %d fades%n", turn, zoom, move, film.cuts(film.takes()));
    }

    @Test
    void eachStopHasItsYear() {
        Object[][] years = {{"cotton", 1809}, {"plan", 1889}, {"ruins", 1955}, {"street", 1850}, {"townhall", 1877}, {"rylands", 1900}, {"votes", 1905}, {"blitz", 1940}, {"baby", 1948}, {"music", 1976}, {"bomb", 1996}, {"laser", 2002}, {"skyline", 2020}, {"today", 2026}};
        for (Object[] y : years) {
            var c = film.chapters().stream().filter(k -> k.id().equals(y[0])).findFirst().orElseThrow();
            assertEquals((int) y[1], new Time(c.last().time()).year(), 5, c.id());
            assertTrue(new Time(c.last().time()).year() > (int) y[1] - 0.6, c.id() + " comes when it is there");
        }
    }

    @Test
    void theOldestMapComesFirstAndAllOfTodayLast() {
        assertArrayEquals(new double[] {0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0}, new Time(0).numbers());
        double[] end = new Time(Time.END).numbers();
        assertEquals(255, end[City.YEAR]);
        assertTrue(end[City.REACH] > 255 * City.UNIT + 90, "all houses stand");
        assertEquals(1, end[City.LATE]);
        assertEquals(0, new Time(4.7).numbers()[City.REACH], "nothing without a known year comes before it was measured");
        for (int k = 0; k < City.PLANS; k++) { // each plan has its own time
            double[] then = new Time(k == 0 ? 0.45 : k).numbers();
            for (int j = 0; j < City.PLANS; j++) {
                assertEquals(j == k ? 1 : 0, then[j], 1e-9, "houses of plan " + j + " at " + k);
                assertEquals(j == k ? 1 : 0, then[City.INK + j], 1e-9, "ink of plan " + j + " at " + k);
            }
            assertEquals(Time.YEARS[k], new Time(k).year(), 1e-9);
        }
    }

    /** What is in the painting, in parts of its width, and where it is, in meters from the middle. */
    @Test
    void thePainterSawTheCathedralAndTheSpireOfSalford() {
        double a = Math.toRadians(Look.YAW);
        double[][] places = {{-22, 550, 540 / 1533.0}, {-1130, 384, 1048 / 1533.0}};
        for (double[] p : places) {
            double dx = p[0] - Look.WYLD[0], dy = p[1] - Look.WYLD[1];
            double u = 0.5 + Look.FOCAL * (dx * Math.cos(a) - dy * Math.sin(a)) / (dx * Math.sin(a) + dy * Math.cos(a)) / City.SHEET_W;
            assertEquals(p[2], u, 0.01, "a place at " + p[0] + ", " + p[1]);
        }
    }

    @Test
    void aPlaceInFrontOfTheCameraIsInTheMiddle() {
        var here = new Look(100, 200, 40, 30, 25, 500, 1100, 0);
        assertArrayEquals(new double[] {0.5, 0.5, 500}, here.seen(100, 200, 40), 1e-6);
        double[] east = new Look(0, 0, 40, 0, 25, 500, 1100, 0).seen(50, 0, 40), high = here.seen(100, 200, 70);
        assertTrue(east[0] > 0.55 && high[1] < 0.45);
        assertEquals(null, here.seen(100, 5000, 9000));
        assertArrayEquals(new double[] {5, 6, 30 + Look.EYES}, Look.street(5, 6, 30, 77, -12).eye(), 1e-9);
    }

    @Test
    void theStreetsHaveNames() {
        var streets = new Streets();
        assertNotNull(film.start("deansgate"));
        double[] eye = film.start("portland").eye();
        assertEquals("Portland Street", streets.name(eye[0], eye[1], null));
        assertEquals(null, streets.name(9000, 9000, null));
    }
}
