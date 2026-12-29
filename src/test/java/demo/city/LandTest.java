package demo.city;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class LandTest {

    private static int cell(int x, int y) {
        return (City.SIDE / 2 - y) * City.SIDE + x + City.SIDE / 2;
    }

    @Test
    void theHeightsAreThoseOfTheCity() {
        var land = Land.read();
        int highest = 0;
        for (int i = 0; i < City.SIDE * City.SIDE; i++) {
            float ground = land.ground().get(i);
            assertTrue(ground > 5 && ground < 120, "ground at " + i + ": " + ground);
            highest = Math.max(highest, land.things().get(i) & 1023);
        }
        assertEquals(197.3, highest / 4.0, 5, "the laser says 197.3 m for the highest place, and smoothing takes some of it");
        assertEquals(0, (land.things().get(cell(-22, 550)) >> 10) & 255, 5, "the cathedral is where the distances begin");
    }

    @Test
    void theTownGrowsFromMapToMap() {
        var land = Land.read();
        var many = new double[City.PLANS];
        for (int i = 0; i < City.PIXELS; i++) {
            int a = land.photo().get(2 * City.PIXELS + i), b = land.photo().get(4 * City.PIXELS + i);
            for (int k = 0; k < many.length; k++) {
                many[k] += ((k < 3 ? a >> 8 * k : b >> 8 * (k - 3)) & 255) < 128 ? 0.25e-4 : 0;
            }
        }
        System.out.printf("hectares of houses: %.1f, %.1f, %.1f, %.1f, %.1f%n", many[0], many[1], many[2], many[3], many[4]);
        assertTrue(many[0] > 4 && many[0] < 12 && many[1] > 110 && many[1] < 190 && many[2] > 330 && many[2] < 480 && many[3] > 400 && many[3] < 500, "the town grows");
        assertTrue(many[4] < many[3] - 40, "after the war there are gaps");
    }

    @Test
    void theDatedBuildingsAreOnTheMapWithTheirYear() {
        var land = Land.read();
        assertTrue(land.dated().size() > 100);
        int found = 0;
        for (var d : land.dated()) {
            assertTrue(d.year() > 1400 && d.year() <= 2020 && Math.abs(d.x()) <= 1500 && Math.abs(d.y()) <= 1500, d.toString());
            int thing = land.things().get(cell(Math.clamp(d.x(), -1499, 1499), Math.clamp(d.y(), -1499, 1499)));
            int step = d.year() <= 1650 ? 1 : d.year() < 1768 ? 2 : d.year() - 1765;
            found += ((thing >> 18) & 255) == step ? 1 : 0;
        }
        assertTrue(found > 0.8 * land.dated().size(), "only " + found); // the middle of some is a yard
    }
}
