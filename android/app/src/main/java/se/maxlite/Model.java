package se.maxlite;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.List;

/** A model file. Fetched once, from the locked address in installation. */
final class Model {
    /** Why, in Swedish. Trying again at once does not help. */
    static final class Problem extends IOException {
        Problem(String why) {
            super(why);
        }
    }

    interface Progress {
        void at(String what, long done);
    }

    private static final int TRIES = 8;
    /** So the phone is not completely full afterwards. */
    private static final long SPARE_BYTES = 500_000_000L;

    private final String what;
    private final String address;
    private final String checksum;
    private final File file;
    private final File part;
    final long bytes;

    private Model(File folder, String what, String name, String address, String checksum, long bytes) {
        folder.mkdirs();
        this.what = what;
        this.address = address;
        this.checksum = checksum;
        this.bytes = bytes;
        file = new File(folder, name);
        part = new File(folder, name + ".del");
    }

    static Model chat(File folder) {
        return new Model(folder, "chattmodellen", BuildConfig.MODEL, BuildConfig.MODEL_URL,
                BuildConfig.MODEL_SHA, BuildConfig.MODEL_BYTES);
    }

    /** Sees pictures, together with the chat model. */
    static Model vision(File folder) {
        return new Model(folder, "bildmodellen", BuildConfig.VISION, BuildConfig.VISION_URL,
                BuildConfig.VISION_SHA, BuildConfig.VISION_BYTES);
    }

    /** Finds the right passage in the documents. */
    static Model search(File folder) {
        return new Model(folder, "sökmodellen", BuildConfig.SEARCH, BuildConfig.SEARCH_URL,
                BuildConfig.SEARCH_SHA, BuildConfig.SEARCH_BYTES);
    }

    static long left(List<Model> models) {
        long left = 0;
        for (Model model : models) if (!model.ready()) left += model.bytes - model.part.length();
        return left;
    }

    static void check(List<Model> models) throws Problem {
        long left = left(models);
        if (left > 0 && models.get(0).file.getParentFile().getUsableSpace() < left + SPARE_BYTES) {
            throw new Problem("Det behövs " + gb(left + SPARE_BYTES) + " GB ledigt på telefonen.");
        }
    }

    File file() {
        return file;
    }

    /** It only gets its name after the checksum was right. */
    boolean ready() {
        return file.length() == bytes;
    }

    void fetch(Progress progress) throws IOException, InterruptedException {
        int failures = 0;
        while (part.length() < bytes) {
            long before = part.length();
            try {
                more(progress);
            } catch (Problem err) {
                throw err;
            } catch (IOException err) {
                failures = part.length() > before ? 1 : failures + 1;
                if (failures >= TRIES) {
                    throw new Problem("Nätet försvann. Det som är hämtat finns kvar.");
                }
                progress.at("Väntar på nätet", part.length());
                Thread.sleep(2_000L * failures);
            }
        }
        if (!checksum.equals(sha(progress))) {
            part.delete();
            throw new Problem("Filen blev fel på vägen. Hämta den igen.");
        }
        if (!part.renameTo(file)) throw new Problem("Modellen gick inte att spara.");
    }

    private void more(Progress progress) throws IOException, InterruptedException {
        long have = part.length();
        HttpURLConnection connection =
                (HttpURLConnection) new URL(address).openConnection();
        try {
            connection.setConnectTimeout(20_000);
            connection.setReadTimeout(30_000);
            connection.setRequestProperty("Accept-Encoding", "identity");
            if (have > 0) connection.setRequestProperty("Range", "bytes=" + have + "-");
            int status = connection.getResponseCode();
            if (status >= 400 && status < 500 && status != 408 && status != 429) {
                throw new Problem("Modellen gick inte att hämta (fel " + status + ").");
            }
            if (status != 200 && status != 206) throw new IOException("status " + status);
            // 200 is the whole file from the start, whatever was asked for.
            boolean append = status == 206;
            long done = append ? have : 0;
            try (InputStream in = connection.getInputStream();
                    FileOutputStream out = new FileOutputStream(part, append)) {
                byte[] buffer = new byte[1 << 17];
                for (int n; (n = in.read(buffer)) > 0; ) {
                    if (Thread.interrupted()) throw new InterruptedException();
                    done += n;
                    if (done > bytes) break;
                    out.write(buffer, 0, n);
                    progress.at("Hämtar " + what, done);
                }
            }
            if (done > bytes) {
                part.delete();
                throw new Problem("Filen har fel storlek.");
            }
        } finally {
            connection.disconnect();
        }
    }

    private String sha(Progress progress) throws IOException, InterruptedException {
        try (InputStream in = new FileInputStream(part)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[1 << 20];
            long done = 0;
            for (int n; (n = in.read(buffer)) > 0; ) {
                if (Thread.interrupted()) throw new InterruptedException();
                digest.update(buffer, 0, n);
                progress.at("Kontrollerar " + what, done += n);
            }
            StringBuilder hex = new StringBuilder();
            for (byte b : digest.digest()) hex.append(String.format("%02x", b));
            return hex.toString();
        } catch (java.security.NoSuchAlgorithmException err) {
            throw new IllegalStateException(err);
        }
    }

    static String gb(long bytes) {
        return String.format(new java.util.Locale("sv"), "%.1f", bytes / 1e9);
    }
}
