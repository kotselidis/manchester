package demo.city;

import java.lang.foreign.MemorySegment;
import java.lang.foreign.ValueLayout;
import java.util.Arrays;
import java.util.List;
import uk.ac.manchester.tornado.api.GridScheduler;
import uk.ac.manchester.tornado.api.KernelContext;
import uk.ac.manchester.tornado.api.TaskGraph;
import uk.ac.manchester.tornado.api.TornadoExecutionPlan;
import uk.ac.manchester.tornado.api.WorkerGrid1D;
import uk.ac.manchester.tornado.api.enums.DataTransferMode;
import uk.ac.manchester.tornado.api.exceptions.TornadoExecutionPlanException;
import uk.ac.manchester.tornado.api.types.arrays.FloatArray;
import uk.ac.manchester.tornado.api.types.arrays.IntArray;

/** Has the GPU draw the pictures. */
final class Painter implements AutoCloseable {

    private static final int PIXELS = City.WIDTH * City.HEIGHT, LOCAL = 64, ENOUGH = 48;

    private final Land land = Land.read();
    private final FloatArray view = new FloatArray(City.VIEW);
    private final IntArray picture = new IntArray(PIXELS);
    private final TornadoExecutionPlan plan;
    private Scene before;
    private final float[][] built = new float[2][]; // of which times the heights are on the GPU
    private int pictures;
    private byte[] ready;

    Painter() {
        var high = new FloatArray(City.HIGH);
        IntArray shapes = land.shapes().cells();
        FloatArray forms = land.shapes().forms();
        var light = new FloatArray(3 * PIXELS);
        var depth = new FloatArray(PIXELS);
        var sum = new FloatArray(3 * PIXELS);
        var graph = new TaskGraph("city")
                .transferToDevice(DataTransferMode.FIRST_EXECUTION, land.ground(), land.things(), shapes, forms, land.photo(), land.walls(), land.far(), land.farPhoto(), land.sheet(), high, light, depth, sum)
                .transferToDevice(DataTransferMode.EVERY_EXECUTION, view)
                .task("build", City::build, new KernelContext(), view, land.ground(), land.things(), shapes, forms, high)
                .task("small", City::highest, new KernelContext(), view, high, 0, City.BLOCKS, City.SIDE, City.SMALL, 8)
                .task("big", City::highest, new KernelContext(), view, high, City.BLOCKS, City.HUGE, City.SMALL, City.BIG, 8)
                .task("draw", City::draw, new KernelContext(), view, high, land.ground(), land.things(), shapes, forms, land.photo(), land.walls(), land.far(), land.farPhoto(), land.sheet(), light, depth)
                .task("develop", City::develop, new KernelContext(), view, light, depth, sum, picture)
                .transferToHost(DataTransferMode.EVERY_EXECUTION, picture);
        var grids = new GridScheduler();
        threads(grids, "city.build", 3 * City.CELLS);
        threads(grids, "city.small", 3 * City.SMALL * City.SMALL);
        threads(grids, "city.big", 3 * City.BIG * City.BIG);
        for (String task : List.of("draw", "develop")) {
            threads(grids, "city." + task, PIXELS);
        }
        plan = new TornadoExecutionPlan(graph.snapshot());
        plan.withGridScheduler(grids);
    }

    private static void threads(GridScheduler grids, String task, int total) {
        var grid = new WorkerGrid1D((total + LOCAL - 1) / LOCAL * LOCAL);
        grid.setLocalWork(LOCAL, 1, 1);
        grids.addWorkerGrid(task, grid);
    }

    /** While nothing moves, each picture makes the edges smoother, until that is good enough. */
    byte[] paint(Scene now) {
        if (now.equals(before) && pictures >= ENOUGH) {
            return ready;
        }
        pictures = now.equals(before) ? pictures + 1 : 0;
        before = now;
        double[] eye = now.look().eye();
        float[] numbers = now.view(ground(eye[0], eye[1]) + (now.look().away() < 10 ? 0.5 : 1.6), pictures);
        numbers[City.AGAIN] = built[0] == null ? 7 : 0; // which heights the GPU has to make again: those of the time, of the other time, and of the places outside
        for (int i = 0; i < 2; i++) {
            float[] time = Arrays.copyOfRange(numbers, i == 0 ? City.TIME : City.OTHER, i == 0 ? City.OTHER : City.VIEW);
            if (!Arrays.equals(time, built[i]) && (built[i] == null || i == 0 || numbers[City.WINDOW] > 0)) {
                numbers[City.AGAIN] = (int) numbers[City.AGAIN] | 1 << i;
                built[i] = time;
            }
        }
        for (int i = 0; i < numbers.length; i++) {
            view.set(i, numbers[i]);
        }
        plan.execute();
        ready = new byte[4 * PIXELS];
        MemorySegment.copy(picture.getSegment(), ValueLayout.JAVA_BYTE, 0, ready, 0, ready.length);
        return ready;
    }

    Land land() {
        return land;
    }

    double ground(double x, double y) {
        double half = City.SIDE / 2.0, wide = City.FAR * City.CELL / 2.0;
        if (Math.abs(x) < half && Math.abs(y) < half) {
            return land.ground().get((int) (half - y) * City.SIDE + (int) (x + half));
        }
        int cx = Math.clamp((int) ((x + wide) / City.CELL), 0, City.FAR - 1), cy = Math.clamp((int) ((wide - y) / City.CELL), 0, City.FAR - 1);
        return land.far().get(cy * City.FAR + cx);
    }

    /** How high something stands in a place, in one of the two times of the last picture. */
    double standing(double x, double y, int time) {
        return City.standing(view, land.ground(), land.shapes().cells(), land.shapes().forms(), time, (float) (x + City.SIDE / 2.0), (float) (City.SIDE / 2.0 - y));
    }

    static String gpu() {
        var device = TornadoExecutionPlan.getDevice(0, 0);
        return device.getPhysicalDevice().getDeviceName().strip() + ", " + device.getTornadoVMBackend().name();
    }

    @Override
    public void close() {
        try {
            plan.close();
        } catch (TornadoExecutionPlanException e) {
            throw new IllegalStateException(e);
        }
    }
}
