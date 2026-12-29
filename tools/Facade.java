///usr/bin/env jbang "$0" "$@" ; exit $?
//JAVA 25
//DEPS io.github.beehive-lab:tornado-api:8.3.1-jdk22plus
//DEPS io.github.beehive-lab:tornado-runtime:8.3.1-jdk22plus
//DEPS io.github.beehive-lab:tornado-drivers-cuda:8.3.1-jdk22plus
//DEPS io.github.beehive-lab:tornado-cublas:8.3.1-jdk22plus
//DEPS io.github.beehive-lab:tornado-cudnn:8.3.1-jdk22plus
//DEPS io.github.beehive-lab:tornado-drivers-metal:8.3.1-jdk22plus
//DEPS ai.beestream:jitnn-core:0.3.0
//DEPS ai.beestream:jitnn-nn:0.3.0
//DEPS ai.beestream:jitnn-gguf:0.3.0
//DEPS org.jboss.logging:jboss-logging:3.6.3.Final
//SOURCES darkroom/*.java
//MAIN darkroom.Facade
//RUNTIME_OPTIONS --add-opens=java.base/java.lang=ALL-UNNAMED --enable-native-access=ALL-UNNAMED --add-modules=jdk.incubator.vector -Xmx12g -XX:MaxDirectMemorySize=24g -XX:+UnlockExperimentalVMOptions -XX:-EnableJVMCI -Djitnn.native=off -Dtornado.device.memory=14GB -Djava.awt.headless=true
package darkroom;

import ai.beestream.jitnn.F;
import ai.beestream.jitnn.Grad;
import ai.beestream.jitnn.JitnnRuntime;
import ai.beestream.jitnn.Tensor;
import ai.beestream.jitnn.io.SafeTensors;
import java.awt.image.BufferedImage;
import java.lang.foreign.Arena;
import java.lang.foreign.MemorySegment;
import java.lang.foreign.ValueLayout;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import javax.imageio.ImageIO;

/** Needs the folder darkroom with the sources of https://github.com/mikepapadim/darkroom beside it, without its web part, and then: jbang Facade.java walls.txt
 * Paints pictures with FLUX.2 klein in jitNN, from words, or from a picture and words. One order in each line of a file: to.png | seed | width x height | from.png or - | words */
public class Facade {

    record Order(Path to, long seed, Frame frame, Path from, String words) {
    }

    record Weight(float[] values, int[] dims) {
    }

    static final Map<String, Weight> weights = new HashMap<>();
    static float[] mean, spread;

    public static void main(String[] args) throws Exception {
        var orders = Files.readAllLines(Path.of(args[0])).stream().filter(l -> !l.isBlank() && !l.startsWith("#")).map(l -> {
            String[] w = l.split("\\s*\\|\\s*", 5), s = w[2].split("x");
            return new Order(Path.of(w[0]), Long.parseLong(w[1]), new Frame(Integer.parseInt(s[1]) / 16, Integer.parseInt(s[0]) / 16), w[3].equals("-") ? null : Path.of(w[3]), w[4]);
        }).filter(o -> !Files.exists(o.to)).toList();
        var home = Path.of(System.getProperty("user.home"), ".cache", "darkroom");
        var vae = home.resolve("flux-2-vae.safetensors");
        read(vae);
        var said = new HashMap<String, float[]>();
        var reader = new PromptReader(home.resolve("Qwen3-4B-Q4_K_M.gguf"), home.resolve("qwen3-tokenizer.json"));
        for (var o : orders) {
            if (!said.containsKey(o.words)) {
                said.put(o.words, reader.read(o.words).toFloatArray());
                JitnnRuntime.reset();
            }
        }
        reader.release();
        JitnnRuntime.reset();
        var seen = new HashMap<Path, float[]>();
        var shapes = new HashMap<Path, Frame>();
        for (var o : orders) {
            if (o.from != null && !seen.containsKey(o.from)) {
                var image = ImageIO.read(o.from.toFile());
                var frame = new Frame(image.getHeight() / 16, image.getWidth() / 16);
                shapes.put(o.from, frame);
                seen.put(o.from, encode(image, frame));
                JitnnRuntime.reset();
            }
        }
        var painter = new Painter(home.resolve("flux-2-klein-4b-Q4_K_M.gguf"));
        var made = new HashMap<Order, float[]>();
        for (var o : orders) {
            long start = System.nanoTime();
            int patches = o.frame.patches();
            var random = new Random(o.seed);
            float[] x = new float[patches * 128];
            for (int i = 0; i < x.length; i++) {
                x[i] = (float) random.nextGaussian();
            }
            if (o.words.equals("same")) { // only through the two halves of the network that packs pictures
                x = seen.get(o.from);
            } else {
                float[] words = said.get(o.words), old = o.from == null ? null : seen.get(o.from);
                Tensor read = Tensor.persistent(Tensor.of(words, 1, PromptReader.LENGTH, words.length / PromptReader.LENGTH));
                Tensor before = old == null ? null : Tensor.persistent(Tensor.of(old, 1, old.length / 128, 128));
                float[] levels = Painter.levels(4, patches);
                for (int step = 0; step < 4; step++) {
                    float[] way = painter.look(Tensor.of(x, 1, patches, 128), o.frame, before, shapes.get(o.from), read, levels[step]).toFloatArray();
                    for (int i = 0; i < x.length; i++) {
                        x[i] += (levels[step + 1] - levels[step]) * way[i];
                    }
                }
                read.release();
                if (before != null) {
                    before.release();
                }
            }
            made.put(o, x);
            System.out.printf("%s %.1f s%n", o.to, (System.nanoTime() - start) / 1e9);
        }
        painter.release();
        JitnnRuntime.reset();
        var developer = new Developer(vae);
        for (var o : orders) {
            var image = Print.image(developer.develop(made.get(o), o.frame.rows(), o.frame.cols()), o.frame);
            JitnnRuntime.reset();
            Files.createDirectories(o.to.getParent());
            ImageIO.write(image, "png", o.to.toFile());
        }
        System.out.println("done " + orders.size());
        System.exit(0);
    }

    static void read(Path file) throws Exception {
        for (var e : SafeTensors.readHeader(file).entries().entrySet()) {
            String name = e.getKey();
            if (name.startsWith("encoder.") || name.startsWith("quant_conv.") || name.startsWith("bn.running")) {
                try (var arena = Arena.ofConfined()) {
                    MemorySegment bytes = arena.allocate(e.getValue().bytes(), 8);
                    SafeTensors.read(file, e.getValue(), bytes);
                    var values = new float[(int) e.getValue().numel()];
                    for (int i = 0; i < values.length; i++) {
                        values[i] = Float.intBitsToFloat(bytes.getAtIndex(ValueLayout.JAVA_SHORT, i) << 16);
                    }
                    weights.put(name, new Weight(values, java.util.Arrays.stream(e.getValue().shape()).mapToInt(Math::toIntExact).toArray()));
                }
            }
        }
        mean = weights.get("bn.running_mean").values;
        spread = weights.get("bn.running_var").values.clone();
        for (int i = 0; i < spread.length; i++) {
            spread[i] = (float) Math.sqrt(spread[i] + 1e-4);
        }
    }

    /** A picture as the painter sees it: 128 numbers for each 16 x 16 pixels. */
    static float[] encode(BufferedImage image, Frame frame) {
        int h = frame.height(), w = frame.width();
        var colors = new float[3 * h * w];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int c = image.getRGB(x, y);
                for (int k = 0; k < 3; k++) {
                    colors[(k * h + y) * w + x] = ((c >> (16 - 8 * k)) & 255) / 127.5f - 1;
                }
            }
        }
        float[] x = step(colors, new int[] {1, 3, h, w}, t -> conv(t, "encoder.conv_in", 1, 1));
        int[] now = shape;
        for (int block = 0; block < 4; block++) {
            String at = "encoder.down_blocks." + block + ".";
            for (int i = 0; i < 2; i++) {
                String layer = at + "resnets." + i + ".";
                x = step(x, now, t -> residual(t, layer));
                now = shape;
            }
            if (block < 3) {
                x = step(x, now, t -> {
                    int[] d = t.shape().dims();
                    Tensor right = Tensor.cat(3, t, Tensor.zeros(d[0], d[1], d[2], 1));
                    return conv(Tensor.cat(2, right, Tensor.zeros(d[0], d[1], 1, d[3] + 1)), at + "downsamplers.0.conv", 2, 0);
                });
                now = shape;
            }
        }
        x = step(x, now, t -> residual(attention(residual(t, "encoder.mid_block.resnets.0."), "encoder.mid_block.attentions.0."), "encoder.mid_block.resnets.1."));
        x = step(x, now, t -> conv(conv(norm(t, "encoder.conv_norm_out").silu(), "encoder.conv_out", 1, 1), "quant_conv", 1, 0));
        int rows = frame.rows(), cols = frame.cols();
        var patches = new float[rows * cols * 128];
        for (int p = 0; p < rows * cols; p++) {
            for (int c = 0; c < 128; c++) {
                int y = p / cols * 2 + (c >> 1 & 1), at = p % cols * 2 + (c & 1);
                patches[p * 128 + c] = (x[((c >> 2) * rows * 2 + y) * cols * 2 + at] - mean[c]) / spread[c];
            }
        }
        return patches;
    }

    static int[] shape;

    static float[] step(float[] x, int[] dims, java.util.function.UnaryOperator<Tensor> work) {
        Tensor y = Grad.inference(() -> work.apply(Tensor.of(x, dims)));
        shape = y.shape().dims();
        float[] out = y.toFloatArray();
        JitnnRuntime.reset();
        return out;
    }

    static Tensor weight(String name) {
        Weight w = weights.get(name);
        return Tensor.of(w.values, w.dims);
    }

    static Tensor conv(Tensor x, String name, int stride, int padding) {
        return F.conv2d(x, weight(name + ".weight"), weight(name + ".bias"), stride, padding, 1, 1);
    }

    static Tensor norm(Tensor x, String name) {
        return F.groupNorm(x, 32, weight(name + ".weight"), weight(name + ".bias"), 1e-6f);
    }

    static Tensor residual(Tensor x, String at) {
        Tensor h = conv(norm(x, at + "norm1").silu(), at + "conv1", 1, 1);
        h = conv(norm(h, at + "norm2").silu(), at + "conv2", 1, 1);
        return h.add(weights.containsKey(at + "conv_shortcut.weight") ? conv(x, at + "conv_shortcut", 1, 0) : x);
    }

    static Tensor attention(Tensor x, String at) {
        int c = x.dim(1), points = x.dim(2) * x.dim(3);
        Tensor h = norm(x, at + "group_norm").reshape(1, c, points).permute(0, 2, 1);
        Tensor seen = F.scaledDotProductAttention(linear(h, at + "to_q"), linear(h, at + "to_k"), linear(h, at + "to_v"), null, false, -1);
        return x.add(linear(seen, at + "to_out.0").permute(0, 2, 1).reshape(1, c, x.dim(2), x.dim(3)));
    }

    static Tensor linear(Tensor x, String name) {
        return F.linear(x, weight(name + ".weight"), weight(name + ".bias"));
    }
}
