package se.maxlite;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.os.PowerManager;
import android.util.Log;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.io.IOException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;

/** Keeps the model and the backend running, also while another app is in front. */
public final class Engine extends Service {
    enum Phase { IDLE, FETCHING, STARTING, READY, FAILED }

    private static final String TAG = "MAXLite";
    private static final String CHANNEL = "igang";
    private static final String STOP = "se.maxlite.STOPPA";

    // What the screen shows. It asks twice a second, see Main.
    static volatile Phase phase = Phase.IDLE;
    static volatile String words = "";
    static volatile long done;
    static volatile long total = 1;
    static volatile String url;

    private Thread work;
    private volatile ModelServer server;
    private volatile SearchServer search;

    static File models(Context context) {
        return new File(context.getNoBackupFilesDir(), "modeller");
    }

    /** What pictures and documents need besides the chat. */
    static List<Model> extras(Context context) {
        return List.of(Model.vision(models(context)), Model.search(models(context)));
    }

    /** Pictures and documents take more room, so the user can do without. */
    static boolean onlyChat(Context context) {
        return context.getSharedPreferences("val", MODE_PRIVATE).getBoolean("bara_chatt", false);
    }

    static void chooseOnlyChat(Context context, boolean only) {
        context.getSharedPreferences("val", MODE_PRIVATE).edit().putBoolean("bara_chatt", only).commit();
    }

    static void end(Context context) {
        context.startService(new Intent(context, Engine.class).setAction(STOP));
    }

    static void start(Context context) {
        phase = Phase.STARTING;
        words = "Startar";
        context.startForegroundService(new Intent(context, Engine.class));
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        if (intent != null && STOP.equals(intent.getAction())) {
            shutDown();
            return START_NOT_STICKY;
        }
        NotificationChannel channel =
                new NotificationChannel(CHANNEL, BuildConfig.NAME + " är igång", NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(1, notice(), ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        } else {
            startForeground(1, notice());
        }
        if (work == null || !work.isAlive()) {
            work = new Thread(this::run, "motor");
            work.start();
        }
        return START_NOT_STICKY;
    }

    private Notification notice() {
        PendingIntent open = PendingIntent.getActivity(
                this, 0, new Intent(this, Main.class), PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop = PendingIntent.getService(
                this, 1, new Intent(this, Engine.class).setAction(STOP), PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.ikon_notis)
                .setContentTitle(BuildConfig.NAME + " är igång")
                .setContentText("Stäng av när du är klar, så blir minnet ledigt.")
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "Stäng av", stop).build())
                .build();
    }

    private void run() {
        try {
            Model model = Model.chat(models(this));
            List<Model> all = new ArrayList<>(List.of(model));
            boolean files = !onlyChat(this);
            if (files) all.addAll(extras(this));
            if (Model.left(all) > 0) fetch(all);
            phase = Phase.STARTING;
            words = "Startar";
            String key = secret();
            server = new ModelServer(this, model.file(),
                    files ? Model.vision(models(this)).file() : null, key, this::tellEngine);
            if (files) search = new SearchServer(this, Model.search(models(this)).file(), key);
            if (!server.tested()) {
                words = "Provar vad som går fortast på din telefon. Det tar några minuter och görs bara en gång";
                server.test();
                words = "Startar";
            }
            startBackend(server.url(), files ? search.url() : "", key);
            if (files) search.start();
            server.start();
            phase = Phase.READY;
        } catch (InterruptedException err) {
            phase = Phase.IDLE;
        } catch (Exception err) {
            Log.e(TAG, "did not start", err);
            endServer();
            words = err instanceof Model.Problem ? err.getMessage() : BuildConfig.NAME + " startade inte. " + err.getMessage();
            phase = Phase.FAILED;
            stopForeground(STOP_FOREGROUND_REMOVE);
        }
    }

    private void fetch(List<Model> models) throws IOException, InterruptedException {
        Model.check(models);
        long all = 0;
        for (Model model : models) all += model.bytes;
        total = all;
        phase = Phase.FETCHING;
        PowerManager.WakeLock awake = getSystemService(PowerManager.class)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "maxlite:hamtar");
        awake.acquire(6 * 3600 * 1000L);
        try {
            long before = 0;
            for (Model model : models) {
                long had = before;
                if (!model.ready()) {
                    model.fetch((what, bytes) -> {
                        words = what;
                        done = had + bytes;
                    });
                }
                before += model.bytes;
            }
        } finally {
            if (awake.isHeld()) awake.release();
        }
    }

    /** Without searchUrl there are no pictures and documents. */
    private void startBackend(String modelUrl, String searchUrl, String key) throws IOException {
        if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
        PyObject backend = Python.getInstance().getModule("telefon");
        int port = ModelServer.freePort(BuildConfig.PORT);
        File data = new File(getNoBackupFilesDir(), "data");
        data.mkdirs();
        backend.callAttr("start", data.getPath(), port, modelUrl, searchUrl, key);
        url = "http://127.0.0.1:" + port;
    }

    /** Shown under Samtal, next to the version. */
    private void tellEngine(String engine) {
        Python.getInstance().getModule("telefon").callAttr("engine", engine);
    }

    private static String secret() {
        byte[] bytes = new byte[24];
        new SecureRandom().nextBytes(bytes);
        StringBuilder hex = new StringBuilder();
        for (byte b : bytes) hex.append(String.format("%02x", b));
        return hex.toString();
    }

    /** Swiped away: that means off. But a download goes on. */
    @Override
    public void onTaskRemoved(Intent intent) {
        if (phase != Phase.FETCHING) shutDown();
    }

    private void endServer() {
        if (server != null) server.stop();
        if (search != null) search.stop();
    }

    /** The whole app ends, since that is the only way to give all the memory back. */
    private void shutDown() {
        Main.close();
        if (work != null) work.interrupt();
        endServer();
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
        new Thread(() -> {
            try {
                if (url != null) {
                    Python.getInstance().getModule("telefon").callAttr("stop");
                    Thread.sleep(1_500); // for a half answer to be saved
                }
            } catch (Exception err) {
                Log.w(TAG, "the backend did not stop by itself", err);
            }
            android.os.Process.killProcess(android.os.Process.myPid());
        }, "avslut").start();
    }
}
