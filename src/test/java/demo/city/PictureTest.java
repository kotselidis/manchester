package demo.city;

import static org.junit.jupiter.api.Assertions.assertTrue;

import java.awt.image.BufferedImage;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import javax.imageio.ImageIO;
import org.junit.jupiter.api.Test;

/** Draws the film. With -Dpictures=folder it also keeps the pictures, with -Dmoments=1,2.5 other moments than usual, and with -Dplaces=x:y:z:yaw:pitch:away:time:night,... places. */
class PictureTest {

    @Test
    void thePicturesOfTheFilm() throws Exception {
        Main.prepareGpu();
        var film = new Film();
        var moments = new java.util.ArrayList<Double>();
        String wanted = System.getProperty("moments", "");
        if (wanted.isBlank()) {
            film.chapters().stream().filter(c -> !c.extra()).forEach(c -> {
                moments.add(c.from() + 0.5 * c.takes());
                moments.add(c.from() + c.takes() - 0.1);
            });
        } else {
            for (String w : wanted.split(",")) {
                moments.add(Double.parseDouble(w));
            }
        }
        try (var painter = new Painter()) {
            int number = 0;
            for (String place : System.getProperty("places", "").split(",")) {
                double[] p = place.isBlank() ? null : java.util.Arrays.stream(place.split(":")).mapToDouble(Double::parseDouble).toArray();
                if (p != null) {
                    keep(painter.paint(new Scene(Look.air(p[0], p[1], p[2], p[3], p[4], p[5]), p[6], 0, p[7], p[6], 0, 1, 0.5)), "place" + number++);
                }
            }
            for (double second : moments) {
                var now = film.at(second);
                byte[] picture = painter.paint(now);
                long start = System.nanoTime();
                for (int i = 0; i < 10; i++) {
                    picture = painter.paint(now);
                }
                System.out.printf("after %.1f s, %s: %.1f ms%n", second, film.chapter(second).id(), (System.nanoTime() - start) / 1e7);
                keep(picture, "at%05.1f".formatted(second));
                double spread = spread(picture);
                assertTrue(spread > 8, "a picture at " + second + ": " + spread);
            }
        }
    }

    private static double spread(byte[] picture) {
        double sum = 0, squares = 0;
        int n = picture.length / 4;
        for (int i = 0; i < n; i++) {
            int g = picture[4 * i + 1] & 255;
            sum += g;
            squares += g * g;
        }
        return Math.sqrt(squares / n - sum / n * (sum / n));
    }

    private static void keep(byte[] picture, String name) throws Exception {
        String folder = System.getProperty("pictures", "");
        if (folder.isBlank()) {
            return;
        }
        var image = new BufferedImage(City.WIDTH, City.HEIGHT, BufferedImage.TYPE_INT_RGB);
        var pixels = ByteBuffer.wrap(picture).order(ByteOrder.BIG_ENDIAN).asIntBuffer();
        for (int i = 0; i < pixels.capacity(); i++) {
            image.setRGB(i % City.WIDTH, i / City.WIDTH, pixels.get(i) >>> 8);
        }
        Files.createDirectories(Path.of(folder));
        ImageIO.write(image, "png", Path.of(folder, name + ".png").toFile());
    }
}
