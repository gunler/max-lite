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

/** Keeps the model and the backend running, also while another app is in front. */
public final class Engine extends Service {
    enum Phase { IDLE, FETCHING, STARTING, READY, FAILED }

    private static final String TAG = "MAXLite";
    private static final String CHANNEL = "igang";
    private static final String STOP = "se.maxlite.STOPPA";
    private static final int PORT = 8760;

    // What the screen shows. It asks twice a second, see Main.
    static volatile Phase phase = Phase.IDLE;
    static volatile String words = "";
    static volatile long done;
    static volatile String url;

    private Thread work;
    private volatile ModelServer server;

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
                new NotificationChannel(CHANNEL, "MAX Lite är igång", NotificationManager.IMPORTANCE_LOW);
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
                .setContentTitle("MAX Lite är igång")
                .setContentText("Stäng av när du är klar, så blir minnet ledigt.")
                .setContentIntent(open)
                .setOngoing(true)
                .addAction(new Notification.Action.Builder(null, "Stäng av", stop).build())
                .build();
    }

    private void run() {
        try {
            Model model = new Model(new File(getNoBackupFilesDir(), "modeller"));
            if (!model.ready()) fetch(model);
            phase = Phase.STARTING;
            words = "Startar";
            String key = secret();
            server = new ModelServer(this, model.file(), key, this::tellEngine);
            if (!server.tested()) {
                words = "Provar vad som går fortast på din telefon. Det tar någon minut och görs bara en gång";
                server.test();
                words = "Startar";
            }
            startBackend(server.url(), key);
            server.start();
            phase = Phase.READY;
        } catch (InterruptedException err) {
            phase = Phase.IDLE;
        } catch (Exception err) {
            Log.e(TAG, "did not start", err);
            endServer();
            words = err instanceof Model.Problem ? err.getMessage() : "MAX Lite startade inte. " + err.getMessage();
            phase = Phase.FAILED;
            stopForeground(STOP_FOREGROUND_REMOVE);
        }
    }

    private void fetch(Model model) throws IOException, InterruptedException {
        phase = Phase.FETCHING;
        PowerManager.WakeLock awake = getSystemService(PowerManager.class)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "maxlite:hamtar");
        awake.acquire(6 * 3600 * 1000L);
        try {
            model.fetch((what, bytes) -> {
                words = what;
                done = bytes;
            });
        } finally {
            if (awake.isHeld()) awake.release();
        }
    }

    private void startBackend(String modelUrl, String key) throws IOException {
        if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
        PyObject backend = Python.getInstance().getModule("telefon");
        int port = ModelServer.freePort(PORT);
        File data = new File(getNoBackupFilesDir(), "data");
        data.mkdirs();
        backend.callAttr("start", data.getPath(), port, modelUrl, key);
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
