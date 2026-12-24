package se.maxlite;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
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
import java.io.File;
import java.io.IOException;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import java.nio.charset.StandardCharsets;

/** First a screen that fetches the model, then the same page as on the Jetson. */
public final class Main extends Activity {
    private static final int SAVE = 1;
    private static WeakReference<Main> shown = new WeakReference<>(null);

    private final Handler clock = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private LinearLayout start;
    private TextView words;
    private ProgressBar bar;
    private Button button;
    private WebView web;
    private String toSave;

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
        title.setText("MAX Lite");
        title.setTextSize(28);
        title.setGravity(Gravity.CENTER);
        words = new TextView(this);
        words.setTextSize(16);
        words.setGravity(Gravity.CENTER);
        words.setPadding(0, gap / 2, 0, gap);
        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(1000);
        button = new Button(this);
        button.setOnClickListener(v -> {
            Engine.start(this);
            look();
        });
        ViewGroup.LayoutParams wide = new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        start.addView(title, wide);
        start.addView(words, wide);
        start.addView(bar, wide);
        start.addView(button, wide);
        root.addView(start);
    }

    @Override
    protected void onStart() {
        super.onStart();
        if (Engine.phase == Engine.Phase.IDLE
                && new Model(new File(getNoBackupFilesDir(), "modeller")).ready()) {
            Engine.start(this);
        }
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
        String size = Model.gb(BuildConfig.MODEL_BYTES);
        boolean busy = phase == Engine.Phase.FETCHING || phase == Engine.Phase.STARTING;
        bar.setVisibility(busy ? View.VISIBLE : View.GONE);
        button.setVisibility(busy ? View.GONE : View.VISIBLE);
        bar.setIndeterminate(phase == Engine.Phase.STARTING);
        if (phase == Engine.Phase.IDLE) {
            words.setText("Först behöver modellen hämtas från Hugging Face. Den är på " + size
                    + " GB, så använd wifi. Sedan körs allt på telefonen, utan internet.");
            button.setText("Hämta modellen");
        } else if (phase == Engine.Phase.FAILED) {
            words.setText(Engine.words);
            button.setText("Försök igen");
        } else if (phase == Engine.Phase.FETCHING) {
            words.setText(Engine.words + " …\n" + Model.gb(Engine.done) + " av " + size + " GB");
            bar.setProgress((int) (Engine.done * 1000 / BuildConfig.MODEL_BYTES));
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

    /** What the page can ask the app to do. See frontend/src/android.d.ts. */
    private final class Page {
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
