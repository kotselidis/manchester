package demo.city;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import org.junit.jupiter.api.Test;

class ShowTest {

    private static final String NOTHING = "{}";

    private static Show.State after(Show show, int pictures, String wish) throws Exception {
        var json = new tools.jackson.databind.ObjectMapper();
        var state = show.frame(json.readValue(wish, Show.Wish.class)).state();
        for (int i = 1; i < pictures; i++) {
            Thread.sleep(20);
            state = show.frame(json.readValue(NOTHING, Show.Wish.class)).state();
        }
        return state;
    }

    @Test
    void theVisitorTravels() throws Exception {
        Main.prepareGpu();
        var show = new Show();
        show.start(null);
        for (int i = 0; i < 600 && !show.ready(); i++) {
            Thread.sleep(100);
        }
        assertTrue(show.ready(), show.doing());
        try {
            var hall = show.film().chapters().stream().filter(c -> c.id().equals("townhall")).findFirst().orElseThrow();
            var then = after(show, 80, "{\"at\":%s,\"names\":true}".formatted(hall.from() + hall.takes() - 1));
            assertEquals("film", then.mode());
            assertEquals("townhall", then.chapter());
            assertEquals(1878, then.year(), 1);
            assertTrue(!then.playing() && !then.labels().isEmpty());
            assertTrue(then.labels().stream().allMatch(l -> l.year() <= then.year()), "no name comes before its building");

            assertEquals("air", after(show, 5, "{\"turn\":[40,0],\"zoom\":1.5,\"names\":false}").mode());
            var stop = after(show, 60, "{\"go\":\"rylands\"}");
            assertTrue(stop.chapter().equals("rylands") && stop.stops().stream().anyMatch(s -> s.id().equals("rylands")), stop.toString());

            var begin = after(show, 150, "{\"go\":\"street:deansgate\",\"time\":7}");
            assertEquals("street", begin.mode());
            assertEquals("Deansgate", begin.street());
            assertEquals(2026, begin.year());
            var drove = after(show, 60, "{\"drive\":[1,0,0,0]}");
            assertTrue(Math.hypot(drove.x() - begin.x(), drove.y() - begin.y()) > 8, "it drives");
            var both = after(show, 60, "{\"drive\":[0,0,0,0],\"window\":1,\"other\":3,\"point\":[0.5,0.5]}");
            assertTrue(both.window() == 1 && both.year() == 2026 && both.otherYear() == 1889, both.toString());

            var there = after(show, 5, "{\"place\":[-300,60],\"yaw\":90,\"window\":0}"); // where a photo was taken
            assertEquals(90, there.yaw(), 0.5);
            assertTrue(there.mode().equals("street") && Math.hypot(there.x() + 300, there.y() - 60) < 30, there.toString());

            // a drive straight into the houses ends in front of them, at any time
            after(show, 5, "{\"window\":0}");
            var wall = after(show, 260, "{\"drive\":[1,0,0.3,1]}");
            assertTrue(Math.abs(wall.x()) < 1500 && Math.abs(wall.y()) < 1500);

            var goes = after(show, 20, "{\"go\":\"film\",\"play\":true,\"at\":37}"); // all at once
            assertTrue(goes.playing() && goes.mode().equals("film") && goes.at() > 37 && goes.at() < 40, goes.toString());
        } finally {
            show.stop(null);
        }
    }
}
