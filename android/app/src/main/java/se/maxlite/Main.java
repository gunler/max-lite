package se.maxlite;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentValues;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.MediaStore;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;
import com.chaquo.python.Python;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/** First a screen that fetches the models, then the same page as on the Jetson. */
public final class Main extends Activity {
    private static final int SAVE = 1;
    private static final int PICK = 2;
    private static WeakReference<Main> shown = new WeakReference<>(null);

    private final Handler clock = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private LinearLayout start;
    private TextView words;
    private ProgressBar bar;
    private Button button;
    private Button without;
    private WebView web;
    private String toSave;
    private ValueCallback<Uri[]> picked;
    private Uri photo;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        shown = new WeakReference<>(this);
        root = new FrameLayout(this);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets space = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(space.left, space.top, space.right, space.bottom);
            return WindowInsets.CONSUMED;
        });
        buildStart();
        setContentView(root);
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 0);
        }
    }

    private void buildStart() {
        int gap = Math.round(24 * getResources().getDisplayMetrics().density);
        start = new LinearLayout(this);
        start.setOrientation(LinearLayout.VERTICAL);
        start.setGravity(Gravity.CENTER);
        start.setPadding(gap, gap, gap, gap);
        TextView title = new TextView(this);
        title.setText(BuildConfig.NAME);
        title.setTextSize(28);
        title.setGravity(Gravity.CENTER);
        words = new TextView(this);
        words.setTextSize(16);
        words.setGravity(Gravity.CENTER);
        words.setPadding(0, gap / 2, 0, gap);
        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(1000);
        button = new Button(this);
        button.setOnClickListener(v -> begin(Engine.phase == Engine.Phase.FAILED && Engine.onlyChat(this)));
        without = new Button(this);
        without.setOnClickListener(v -> begin(true));
        ViewGroup.LayoutParams wide = new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        start.addView(title, wide);
        start.addView(words, wide);
        start.addView(bar, wide);
        start.addView(button, wide);
        start.addView(without, wide);
        root.addView(start);
    }

    private void begin(boolean onlyChat) {
        Engine.chooseOnlyChat(this, onlyChat);
        Engine.start(this);
        look();
    }

    private boolean complete() {
        return Model.chat(Engine.models(this)).ready()
                && (Engine.onlyChat(this) || Model.left(Engine.extras(this)) == 0);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (Engine.phase == Engine.Phase.IDLE && complete()) Engine.start(this);
        look();
    }

    @Override
    protected void onStop() {
        super.onStop();
        clock.removeCallbacksAndMessages(null);
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }

    static void close() {
        Main main = shown.get();
        if (main != null) main.finishAndRemoveTask();
    }

    private void look() {
        clock.removeCallbacksAndMessages(null);
        Engine.Phase phase = Engine.phase;
        if (phase == Engine.Phase.READY) {
            if (web == null) open();
            return;
        }
        List<Model> chat = List.of(Model.chat(Engine.models(this)));
        boolean hasChat = chat.get(0).ready();
        long extra = Model.left(Engine.extras(this));
        String all = Model.gb(Model.left(chat) + extra);
        boolean busy = phase == Engine.Phase.FETCHING || phase == Engine.Phase.STARTING;
        bar.setVisibility(busy ? View.VISIBLE : View.GONE);
        button.setVisibility(busy ? View.GONE : View.VISIBLE);
        without.setVisibility(busy || extra == 0 ? View.GONE : View.VISIBLE);
        without.setText(hasChat ? "Inte nu, bara chatt" : "Bara chatt (" + Model.gb(Model.left(chat)) + " GB)");
        bar.setIndeterminate(phase == Engine.Phase.STARTING);
        if (phase == Engine.Phase.IDLE) {
            words.setText(hasChat
                    ? "Nu kan " + BuildConfig.NAME + " läsa bilder och dokument. Det kräver två modeller till, "
                            + all + " GB. De körs också på telefonen. Använd wifi."
                    : "Först behöver modellerna hämtas från Hugging Face. De är på " + all
                            + " GB, så använd wifi. Sedan körs allt på telefonen, utan internet.");
            button.setText("Hämta (" + all + " GB)");
        } else if (phase == Engine.Phase.FAILED) {
            words.setText(Engine.words);
            button.setText("Försök igen");
        } else if (phase == Engine.Phase.FETCHING) {
            words.setText(Engine.words + " …\n" + Model.gb(Engine.done) + " av " + Model.gb(Engine.total) + " GB");
            bar.setProgress((int) (Engine.done * 1000 / Engine.total));
        } else {
            words.setText(Engine.words + " …");
        }
        if (busy) clock.postDelayed(this::look, 500);
    }

    private void open() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.bakgrund));
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.addJavascriptInterface(new Page(), "maxLiteAndroid");
        web.setWebViewClient(new WebViewClient() {
            /** Only our own page is shown here. Links in an answer go to the browser. */
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri to = request.getUrl();
                if (to.toString().startsWith(Engine.url + "/")) return false;
                if ("https".equals(to.getScheme()) || "http".equals(to.getScheme())) {
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW, to));
                    } catch (ActivityNotFoundException err) {
                        say("Ingen webbläsare hittades.");
                    }
                }
                return true;
            }

            /** Without this, Android ends the whole app when it takes the memory of the page. */
            @Override
            public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
                root.removeView(view);
                view.destroy();
                web = null;
                clock.post(Main.this::look);
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> answer,
                    FileChooserParams wanted) {
                if (picked != null) picked.onReceiveValue(null);
                picked = answer;
                pick(wanted);
                return true;
            }
        });
        CookieManager cookies = CookieManager.getInstance();
        String cookie = Python.getInstance().getModule("telefon")
                .callAttr("cookie", cookies.getCookie(Engine.url)).toString();
        cookies.setCookie(Engine.url,
                cookie + "; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict",
                saved -> {
                    if (web != null) web.loadUrl(Engine.url + "/");
                });
        root.removeAllViews();
        root.addView(web);
    }

    /** Files from the phone, and the camera when the page takes pictures. */
    private void pick(WebChromeClient.FileChooserParams wanted) {
        boolean pictures = false;
        List<String> types = new ArrayList<>();
        for (String type : String.join(",", wanted.getAcceptTypes()).split(",")) {
            switch (type.trim()) {
                case "image/*" -> {
                    pictures = true;
                    types.add("image/*");
                }
                case ".pdf" -> types.add("application/pdf");
                case ".docx" -> types.add(
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document");
                // Many phones do not know what Markdown is.
                case ".md" -> types.addAll(List.of("text/markdown", "application/octet-stream"));
                case ".txt" -> types.add("text/plain");
                default -> { }
            }
        }
        boolean several = wanted.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE;
        // Not ACTION_GET_CONTENT: there Android may only offer pictures.
        Intent files = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]))
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, several);
        List<Intent> more = new ArrayList<>();
        Intent choice = Intent.createChooser(files, pictures ? "Bild eller dokument" : "Dokument");
        photo = null;
        if (pictures) {
            try {
                // The photo ends up among the user's own, as from any camera.
                photo = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, new ContentValues());
            } catch (RuntimeException err) {
                Log.w("MAXLite", "no place for a photo", err);
            }
        }
        if (photo != null) {
            Intent camera = new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, photo)
                    .addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            camera.setClipData(ClipData.newRawUri("", photo));
            more.add(camera);
        }
        if (pictures && Build.VERSION.SDK_INT >= 33) {
            Intent gallery = new Intent(MediaStore.ACTION_PICK_IMAGES).setType("image/*");
            if (several) gallery.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, Math.min(10, MediaStore.getPickImagesMaxLimit()));
            more.add(gallery);
        }
        choice.putExtra(Intent.EXTRA_INITIAL_INTENTS, more.toArray(new Intent[0]));
        try {
            startActivityForResult(choice, PICK);
        } catch (ActivityNotFoundException err) {
            say("Det gick inte att välja filer.");
            receive(null);
        }
    }

    private void receive(Uri[] files) {
        if (picked != null) picked.onReceiveValue(files);
        picked = null;
        if (photo != null && (files == null || files.length != 1 || !photo.equals(files[0]))) {
            getContentResolver().delete(photo, null, null); // never taken
        }
        photo = null;
    }

    private boolean taken() {
        if (photo == null) return false;
        try (InputStream in = getContentResolver().openInputStream(photo)) {
            return in != null && in.read() >= 0;
        } catch (IOException err) {
            return false;
        }
    }

    private void received(int result, Intent data) {
        List<Uri> files = new ArrayList<>();
        if (result == RESULT_OK) {
            ClipData several = data == null ? null : data.getClipData();
            if (several != null) {
                for (int i = 0; i < several.getItemCount(); i++) files.add(several.getItemAt(i).getUri());
            } else if (data != null && data.getData() != null) {
                files.add(data.getData());
            } else if (taken()) {
                files.add(photo);
            }
            // Another app must not be able to point at the files of this one.
            files.removeIf(uri -> uri == null || !"content".equals(uri.getScheme()));
        }
        receive(files.isEmpty() ? null : files.toArray(new Uri[0]));
    }

    /** What the page can ask the app to do. See frontend/src/android.d.ts. */
    private final class Page {
        /** Shows the question about pictures and documents again, at the next start. */
        @JavascriptInterface
        public void addFiles() {
            runOnUiThread(() -> {
                Engine.chooseOnlyChat(Main.this, false);
                say("Öppna " + BuildConfig.NAME + " igen för att hämta det som behövs.");
                Engine.end(Main.this);
            });
        }

        @JavascriptInterface
        public void save(String name, String text) {
            runOnUiThread(() -> {
                toSave = text;
                startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/octet-stream")
                        .putExtra(Intent.EXTRA_TITLE, name), SAVE);
            });
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request == PICK) {
            received(result, data);
            return;
        }
        if (request != SAVE || result != RESULT_OK || data == null || toSave == null) return;
        try (OutputStream out = getContentResolver().openOutputStream(data.getData(), "wt")) {
            out.write(toSave.getBytes(StandardCharsets.UTF_8));
            say("Sparat.");
        } catch (IOException err) {
            say("Filen gick inte att spara.");
        }
        toSave = null;
    }

    private void say(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }
}
