package se.maxlite;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.os.Build;
import android.util.Base64;
import android.util.Log;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * llama-server, a program of its own. Runs on the processor or on the graphics chip, whichever was
 * fastest on this very phone. Many phones say they have Vulkan and then crash, answer nonsense or
 * are slower, so the graphics chip has to show that it works before it is used.
 */
final class ModelServer {
    private static final String TAG = "MAXLite";
    private static final String PROCESSOR = "";
    private static final int RESTARTS = 3;
    private static final int LOAD_S = 180;
    private static final int ANSWER_S = 180;
    /** A usual turn: this much to read and this much to write. */
    private static final int READ_TOKENS = 500;
    private static final int WRITE_TOKENS = 150;
    private static final String NUMBER = "47";

    /** Tokens per second. */
    private static final class Speed {
        final double read;
        final double write;

        Speed(double read, double write) {
            this.read = read;
            this.write = write;
        }

        double seconds() {
            return READ_TOKENS / read + WRITE_TOKENS / write;
        }
    }

    private final Context context;
    private final File model;
    private final File vision;
    private final String key;
    private final Consumer<String> onEngine;
    private final SharedPreferences known;
    private final int port;
    private volatile Process running;
    private volatile boolean stopping;
    private volatile String device = PROCESSOR;
    /** The graphics chip is also the best for pictures. */
    private volatile boolean sees;
    /** Seconds for a picture in the last test, or 0 when it was not read right. */
    private double look;

    /**
     * onEngine is told what the model runs on, in Swedish, also when that changes.
     * Without vision, which may be null, the model cannot see pictures.
     */
    ModelServer(Context context, File model, File vision, String key, Consumer<String> onEngine) throws IOException {
        this.context = context;
        this.model = model;
        this.vision = vision;
        this.key = key;
        this.onEngine = onEngine;
        known = context.getSharedPreferences("motor", Context.MODE_PRIVATE);
        port = freePort(0);
    }

    String url() {
        return "http://127.0.0.1:" + port;
    }

    /** Has to be asked again after an update of the phone, which may bring another driver. */
    private String thisPhone() {
        return BuildConfig.VERSION_CODE + (vision == null ? " " : " bilder ") + Build.FINGERPRINT;
    }

    boolean tested() {
        return thisPhone().equals(known.getString("telefon", null));
    }

    /** Takes a minute or two, once. */
    void test() throws IOException, InterruptedException {
        sees = false;
        String gpu = graphics();
        if (gpu.equals(known.getString("provar", null))) {
            Log.w(TAG, "the last test of " + gpu + " never ended");
            choose(PROCESSOR, "Processorn. Grafikkretsen klarade inte provet.");
            return;
        }
        if (gpu.isEmpty()) {
            choose(PROCESSOR, "Processorn. Ingen grafikkrets gick att använda.");
            return;
        }
        Speed slow = measure(PROCESSOR);
        double slowLook = look;
        // If the phone goes down with it, the next start sees this.
        known.edit().putString("provar", gpu).commit();
        Speed fast = measure(gpu);
        if (stopping) throw new InterruptedException(); // says nothing about the phone
        // Pictures are a test of their own: a graphics chip can write well and still see wrong.
        sees = look > 0 && (slowLook == 0 || look < slowLook);
        if (vision != null) Log.i(TAG, "a picture took " + slowLook + " s, and " + look + " s on " + gpu);
        if (fast == null) {
            choose(PROCESSOR, "Processorn" + words(slow) + ". Grafikkretsen klarade inte provet.");
        } else if (slow != null && slow.seconds() <= fast.seconds()) {
            choose(PROCESSOR, "Processorn" + words(slow) + ". Grafikkretsen var långsammare" + words(fast) + ".");
        } else {
            choose(gpu, "Grafikkretsen" + words(fast) + ". Processorn" + words(slow) + ".");
        }
    }

    private static String words(Speed speed) {
        return speed == null ? "" : String.format(new Locale("sv"),
                " (läser %.0f, skriver %.1f tokens/s)", speed.read, speed.write);
    }

    private void choose(String device, String words) {
        Log.i(TAG, "engine: " + words);
        known.edit().putString("telefon", thisPhone()).putString("enhet", device).putBoolean("ser", sees)
                .putString("ord", words).remove("provar").commit();
    }

    /** Snapdragon has OpenCL made for it. The others have Vulkan. */
    private String graphics() throws IOException, InterruptedException {
        Process process = builder(context, key, List.of("--list-devices")).start();
        String vulkan = "";
        String opencl = "";
        Thread guard = endAfter(process, 30);
        try (BufferedReader lines = reader(process)) {
            for (String line; (line = lines.readLine()) != null; ) {
                Log.i(TAG, line);
                String name = line.trim().split(":", 2)[0];
                if (!line.startsWith("  ") || !line.contains(":")) continue;
                if (opencl.isEmpty() && name.startsWith("GPUOpenCL")) opencl = name;
                if (vulkan.isEmpty() && name.startsWith("Vulkan")) vulkan = name;
            }
        } catch (IOException err) {
            Log.w(TAG, "the devices could not be listed", err);
        } finally {
            guard.interrupt();
            end(process);
        }
        return opencl.isEmpty() ? vulkan : opencl;
    }

    /** Null when it did not load, or does not answer as it should. */
    private Speed measure(String device) throws IOException, InterruptedException {
        look = 0;
        boolean gpu = !device.isEmpty();
        Process process = builder(context, key, serverArguments(device, gpu)).start();
        running = process;
        new Thread(() -> log(process), "prov").start();
        try {
            long last = System.nanoTime() + TimeUnit.SECONDS.toNanos(LOAD_S);
            while (!healthy()) {
                if (!process.isAlive() || System.nanoTime() > last) return null;
                Thread.sleep(250);
            }
            // The first answer also makes the phone build the programs for the graphics chip.
            String said = said(ask("Vad heter Sveriges huvudstad? Svara med ett ord.", 12));
            if (!said.toLowerCase(Locale.ROOT).contains("stockholm")) {
                Log.w(TAG, "wrong answer from " + device + ": " + said);
                return null;
            }
            StringBuilder text = new StringBuilder("Läs texten och skriv sedan en lång berättelse om hamnen.\n");
            for (int i = 1; i <= 25; i++) {
                text.append("Dag ").append(i).append(" kom båt nummer ").append(i * 7)
                        .append(" till hamnen med fisk, ved och post från öarna.\n");
            }
            JSONObject timings = ask(text.toString(), 48).getJSONObject("timings");
            Speed speed = new Speed(timings.getDouble("prompt_per_second"),
                    timings.getDouble("predicted_per_second"));
            if (speed.read <= 0 || speed.write <= 0) return null;
            if (vision != null) look = lookAtPicture();
            return speed;
        } catch (IOException | JSONException err) {
            Log.w(TAG, "the test failed on " + (device.isEmpty() ? "the processor" : device), err);
            return null;
        } finally {
            running = null;
            end(process);
        }
    }

    private double lookAtPicture() {
        Bitmap picture = Bitmap.createBitmap(640, 480, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(picture);
        canvas.drawColor(Color.WHITE);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setTextSize(220);
        canvas.drawText(NUMBER, 190, 310, paint);
        ByteArrayOutputStream file = new ByteArrayOutputStream();
        picture.compress(Bitmap.CompressFormat.PNG, 100, file);
        String address = "data:image/png;base64," + Base64.encodeToString(file.toByteArray(), Base64.NO_WRAP);
        long begun = System.nanoTime();
        try {
            JSONArray content = new JSONArray()
                    .put(new JSONObject().put("type", "image_url")
                            .put("image_url", new JSONObject().put("url", address)))
                    .put(new JSONObject().put("type", "text")
                            .put("text", "Vilket tal står på bilden? Svara bara med talet."));
            String said = said(ask(content, 12));
            if (said.contains(NUMBER)) return (System.nanoTime() - begun) / 1e9;
            Log.w(TAG, "saw the picture as: " + said);
        } catch (IOException | JSONException err) {
            Log.w(TAG, "the picture was not read", err);
        }
        return 0;
    }

    private static String said(JSONObject answer) throws JSONException {
        return answer.getJSONArray("choices").getJSONObject(0).getJSONObject("message").getString("content");
    }

    private boolean healthy() {
        try {
            HttpURLConnection connection = (HttpURLConnection) new URL(url() + "/health").openConnection();
            connection.setConnectTimeout(1_000);
            connection.setReadTimeout(2_000);
            try {
                return connection.getResponseCode() == 200;
            } finally {
                connection.disconnect();
            }
        } catch (IOException err) {
            return false;
        }
    }

    /** The question is a text, or a list with a picture in it. */
    private JSONObject ask(Object question, int tokens) throws IOException, JSONException {
        JSONObject body = new JSONObject()
                .put("messages", new JSONArray().put(new JSONObject().put("role", "user").put("content", question)))
                .put("max_tokens", tokens).put("temperature", 0)
                .put("chat_template_kwargs", new JSONObject().put("enable_thinking", false));
        HttpURLConnection connection =
                (HttpURLConnection) new URL(url() + "/v1/chat/completions").openConnection();
        try {
            connection.setReadTimeout(ANSWER_S * 1000);
            connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", "application/json");
            connection.setRequestProperty("Authorization", "Bearer " + key);
            try (OutputStream out = connection.getOutputStream()) {
                out.write(body.toString().getBytes(StandardCharsets.UTF_8));
            }
            try (InputStream in = connection.getInputStream()) {
                return new JSONObject(new String(in.readAllBytes(), StandardCharsets.UTF_8));
            }
        } finally {
            connection.disconnect();
        }
    }

    void start() throws IOException {
        device = known.getString("enhet", PROCESSOR);
        sees = known.getBoolean("ser", false);
        onEngine.accept(known.getString("ord", ""));
        Process first = builder(context, key, serverArguments(device, sees)).start();
        running = first;
        new Thread(() -> watch(first), "chatt").start();
    }

    /** Starts it again if Android closed it to get memory. A graphics chip that fails is not used again. */
    private void watch(Process process) {
        int restarts = 0;
        while (true) {
            log(process);
            try {
                int code = process.waitFor();
                Log.w(TAG, "the model ended with " + code);
                if (stopping) return;
                boolean closedByAndroid = code == 137;
                if (!device.isEmpty() && (!closedByAndroid || restarts == RESTARTS)) {
                    device = PROCESSOR;
                    restarts = 0;
                    choose(PROCESSOR, "Processorn. Grafikkretsen slutade fungera.");
                    onEngine.accept(known.getString("ord", ""));
                } else if (restarts++ == RESTARTS) {
                    return;
                }
                Thread.sleep(1_000);
                process = builder(context, key, serverArguments(device, sees)).start();
                running = process;
                if (stopping) process.destroy();
            } catch (IOException | InterruptedException err) {
                Log.e(TAG, "the model did not start again", err);
                return;
            }
        }
    }

    void stop() {
        stopping = true;
        known.edit().remove("provar").commit();
        Process process = running;
        if (process != null) process.destroy();
    }

    private List<String> serverArguments(String device, boolean seesOnDevice) {
        List<String> all = new ArrayList<>(List.of("-m", model.getPath(), "--alias", "chatt",
                "--host", "127.0.0.1", "--port", String.valueOf(port), "--parallel", "1",
                "--cache-ram", "0", "--ctx-size", "36864", "--jinja", "--lazy-mode", "on",
                "--load-mode", "mmap", "--temp", "1.0", "--top-p", "0.95", "--no-webui",
                "--threads", String.valueOf(threads())));
        all.addAll(device.isEmpty()
                ? List.of("--device", "none", "--n-gpu-layers", "0")
                : List.of("--device", device, "--n-gpu-layers", "999"));
        if (vision != null) {
            all.addAll(List.of("--mmproj", vision.getPath()));
            if (device.isEmpty() || !seesOnDevice) all.add("--no-mmproj-offload");
        }
        return all;
    }

    /** Android only runs programs from the folder with the libraries of the app. */
    static ProcessBuilder builder(Context context, String key, List<String> arguments) {
        String folder = context.getApplicationInfo().nativeLibraryDir;
        List<String> command = new ArrayList<>(List.of(folder + "/libllama-server.so"));
        command.addAll(arguments);
        ProcessBuilder builder = new ProcessBuilder(command).redirectErrorStream(true);
        builder.directory(context.getCacheDir());
        // OpenCL belongs to the phone and is not where programs usually look. Only on Snapdragon,
        // since other files there could come in the way of Vulkan.
        boolean snapdragon = "qcom".equals(Build.HARDWARE);
        builder.environment().put("LD_LIBRARY_PATH", snapdragon ? folder + ":/vendor/lib64" : folder);
        builder.environment().put("LLAMA_API_KEY", key); // not in the arguments, where it shows
        // It has no real graphics chip, and such are left out unless they are asked for.
        if (BuildConfig.EMULATOR) builder.environment().put("GGML_VK_VISIBLE_DEVICES", "0");
        return builder;
    }

    private static BufferedReader reader(Process process) {
        return new BufferedReader(new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8));
    }

    static void log(Process process) {
        try (BufferedReader lines = reader(process)) {
            for (String line; (line = lines.readLine()) != null; ) Log.i(TAG, line);
        } catch (IOException err) {
            Log.w(TAG, "the log of the model ended: " + err.getMessage());
        }
    }

    private static Thread endAfter(Process process, int seconds) {
        Thread guard = new Thread(() -> {
            try {
                Thread.sleep(seconds * 1000L);
                process.destroyForcibly();
            } catch (InterruptedException done) {
                // It ended by itself.
            }
        }, "vakt");
        guard.start();
        return guard;
    }

    /** Waits, so that the next one gets its memory. */
    private static void end(Process process) throws InterruptedException {
        process.destroy();
        if (!process.waitFor(5, TimeUnit.SECONDS)) process.destroyForcibly().waitFor(5, TimeUnit.SECONDS);
    }

    /** The slow cores only hold the fast ones back. */
    static int threads() {
        return Math.max(2, Math.min(4, Runtime.getRuntime().availableProcessors() / 2));
    }

    static int freePort(int wanted) throws IOException {
        InetAddress here = InetAddress.getByName("127.0.0.1");
        try (ServerSocket socket = new ServerSocket(wanted, 1, here)) {
            return socket.getLocalPort();
        } catch (IOException err) {
            if (wanted == 0) throw err;
            return freePort(0);
        }
    }
}
