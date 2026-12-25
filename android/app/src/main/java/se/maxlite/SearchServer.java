package se.maxlite;

import android.content.Context;
import android.util.Log;
import java.io.File;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * The small model that finds the right passage in the documents. Always on the processor, which is
 * fast enough. Lets go of its memory (0.5 GB) when nobody has searched for a while.
 */
final class SearchServer {
    private static final String TAG = "MAXLite";
    private static final int IDLE_S = 300;
    private static final int MOST_WAIT_S = 60;

    private final Context context;
    private final File model;
    private final String key;
    private final int port;
    private volatile Process running;
    private volatile boolean stopping;

    SearchServer(Context context, File model, String key) throws IOException {
        this.context = context;
        this.model = model;
        this.key = key;
        port = ModelServer.freePort(0);
    }

    String url() {
        return "http://127.0.0.1:" + port;
    }

    void start() {
        new Thread(this::run, "sok").start();
    }

    /** Starts it again when it ends. Documents that wait for it are tried again by the backend. */
    private void run() {
        int wait = 1;
        try {
            while (!stopping) {
                long begun = System.nanoTime();
                Process process = ModelServer.builder(context, key, List.of("-m", model.getPath(),
                        "--alias", "bge-m3", "--host", "127.0.0.1", "--port", String.valueOf(port),
                        "--parallel", "1", "--cache-ram", "0", "--embeddings", "--pooling", "cls",
                        "--ctx-size", "2048", "--batch-size", "2048", "--ubatch-size", "2048",
                        "--load-mode", "mmap", "--no-webui", "--device", "none", "--n-gpu-layers", "0",
                        "--sleep-idle-seconds", String.valueOf(IDLE_S),
                        "--threads", String.valueOf(ModelServer.threads()))).start();
                running = process;
                if (stopping) process.destroy();
                ModelServer.log(process);
                int code = process.waitFor();
                if (stopping) return;
                Log.w(TAG, "the search model ended with " + code);
                boolean worked = System.nanoTime() - begun > TimeUnit.MINUTES.toNanos(1);
                wait = worked ? 1 : Math.min(wait * 2, MOST_WAIT_S);
                Thread.sleep(wait * 1000L);
            }
        } catch (IOException | InterruptedException err) {
            Log.e(TAG, "the search model did not start", err);
        }
    }

    void stop() {
        stopping = true;
        Process process = running;
        if (process != null) process.destroy();
    }
}
