package com.advantagepro.vpnallocation;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.print.PrintAttributes;
import android.print.PrintManager;
import android.util.Base64;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;

/** Shows the phone screens (assets/www) and gives them what a web page cannot do:
 *  internet calls to the online database, WhatsApp / Gmail with the VPN document
 *  attached, sharing Excel files, printing / saving the PDF slip, choosing an
 *  Excel file to import, the clipboard and fast password work. */
public class MainActivity extends Activity {
    static final String DOC_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
    static final int PICK_FILE = 41;
    private WebView web;
    private WebView printView;                       // kept alive while Android prints
    private ValueCallback<Uri[]> fileCallback;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Window w = getWindow();
        if (Build.VERSION.SDK_INT >= 21) {
            w.setStatusBarColor(Color.parseColor("#100D1B"));
            w.setNavigationBarColor(Color.parseColor("#100D1B"));
        }
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#100D1B"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(true);
        s.setTextZoom(100);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url.startsWith("file:")) return false;
                openUrlNow(url);
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("*/*");
                pick.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        "application/vnd.ms-excel", "application/octet-stream"});
                try {
                    startActivityForResult(Intent.createChooser(pick, "Choose the Excel file"), PICK_FILE);
                } catch (ActivityNotFoundException e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(), "Android");
        setContentView(web);
        if (state != null) web.restoreState(state);
        else web.loadUrl("file:///android_asset/www/index.html");
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILE && fileCallback != null) {
            Uri uri = (result == RESULT_OK && data != null) ? data.getData() : null;
            fileCallback.onReceiveValue(uri == null ? null : new Uri[]{uri});
            fileCallback = null;
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript("window.__back ? window.__back() : '0'", value -> {
            if (value == null || !value.contains("1")) closeApp();
        });
    }

    @SuppressWarnings("deprecation")
    private void closeApp() {
        super.onBackPressed();
    }

    void openUrlNow(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (ActivityNotFoundException e) {
            // nothing can open it
        }
    }

    class Bridge {
        /** POST to the online database on a background thread; answers via window.__nativeDone. */
        @JavascriptInterface
        public void httpPost(final String id, final String url, final String token, final String body) {
            new Thread(() -> {
                int status;
                String text;
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(30000);
                    c.setRequestMethod("POST");
                    c.setDoOutput(true);
                    c.setRequestProperty("Content-Type", "application/json");
                    if (token != null && !token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
                    OutputStream os = c.getOutputStream();
                    os.write(body.getBytes(StandardCharsets.UTF_8));
                    os.close();
                    status = c.getResponseCode();
                    InputStream is = status >= 400 ? c.getErrorStream() : c.getInputStream();
                    ByteArrayOutputStream buf = new ByteArrayOutputStream();
                    if (is != null) {
                        byte[] b = new byte[8192];
                        int n;
                        while ((n = is.read(b)) > 0) buf.write(b, 0, n);
                        is.close();
                    }
                    text = buf.toString("UTF-8");
                } catch (Exception e) {
                    status = 0;
                    text = "No internet connection (" + e.getClass().getSimpleName() + ")";
                }
                final String js = "window.__nativeDone('" + id + "'," + status + ",'"
                        + Base64.encodeToString(text.getBytes(StandardCharsets.UTF_8), Base64.NO_WRAP) + "')";
                runOnUiThread(() -> web.evaluateJavascript(js, null));
            }).start();
        }

        /** Staff password check: PBKDF2-HMAC-SHA256, same as the PC (user_service._hash). */
        @JavascriptInterface
        public String pbkdf2(String password, String saltHex, int iterations) {
            try {
                return Secrets.pbkdf2(password, saltHex, iterations);
            } catch (Exception e) {
                return "";
            }
        }

        /** Opens machine passwords saved as "shk1:" (services/secret_store.py). */
        @JavascriptInterface
        public String sharedDecrypt(String stored, String secret) {
            try {
                return Secrets.sharedDecrypt(Base64.decode(stored.substring(5), Base64.DEFAULT), secret);
            } catch (Exception e) {
                return "";
            }
        }

        /** Locks a machine password the same way the PC does ("shk1:..."). */
        @JavascriptInterface
        public String sharedEncrypt(String text, String secret) {
            try {
                return "shk1:" + Base64.encodeToString(Secrets.sharedEncrypt(text, secret), Base64.NO_WRAP);
            } catch (Exception e) {
                return "";
            }
        }

        /** WhatsApp or Gmail with the message AND the course's VPN document attached.
         *  Returns "ok" or a short message for the staff. */
        @JavascriptInterface
        public String share(String kind, String docName, String text, String waNumber, String email, String subject) {
            Uri doc = Uri.parse("content://" + DocProvider.AUTHORITY + "/" + Uri.encode(docName));
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType(DOC_MIME);
            send.putExtra(Intent.EXTRA_STREAM, doc);
            send.putExtra(Intent.EXTRA_TEXT, text);
            send.setClipData(ClipData.newRawUri(docName, doc));
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ArrayList<String> apps = new ArrayList<>();
            if ("whatsapp".equals(kind)) {
                send.putExtra("jid", waNumber + "@s.whatsapp.net"); // opens this candidate's chat directly
                apps.add("com.whatsapp");
                apps.add("com.whatsapp.w4b");
            } else {
                send.putExtra(Intent.EXTRA_EMAIL, new String[]{email});
                send.putExtra(Intent.EXTRA_SUBJECT, subject);
                apps.add("com.google.android.gm");
            }
            for (String pkg : apps) {
                try {
                    Intent i = new Intent(send);
                    i.setPackage(pkg);
                    startActivity(i);
                    return "ok";
                } catch (ActivityNotFoundException e) {
                    // try the next app
                }
            }
            try {
                startActivity(Intent.createChooser(send, "whatsapp".equals(kind) ? "Send on" : "Send email with"));
                return "ok";
            } catch (ActivityNotFoundException e) {
                return "whatsapp".equals(kind) ? "WhatsApp is not installed on this phone." : "Gmail is not installed on this phone.";
            }
        }

        /** Saves a file the app made (Excel report) and opens "Share / Open with". */
        @JavascriptInterface
        public String shareFile(String name, String base64, String title) {
            if (!DocProvider.safe(name)) return "Bad file name";
            try {
                File f = new File(DocProvider.shareDir(MainActivity.this), name);
                try (FileOutputStream os = new FileOutputStream(f)) {
                    os.write(Base64.decode(base64, Base64.DEFAULT));
                }
                Uri uri = Uri.parse("content://" + DocProvider.AUTHORITY + "/share/" + Uri.encode(name));
                Intent send = new Intent(Intent.ACTION_SEND);
                send.setType(DocProvider.mime(name));
                send.putExtra(Intent.EXTRA_STREAM, uri);
                send.putExtra(Intent.EXTRA_SUBJECT, title);
                send.setClipData(ClipData.newRawUri(name, uri));
                send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivity(Intent.createChooser(send, title));
                return "ok";
            } catch (Exception e) {
                return "Could not share the file: " + e.getMessage();
            }
        }

        /** Booking slip: Android's print screen, where "Save as PDF" or a printer can be chosen. */
        @JavascriptInterface
        public void printHtml(final String html, final String jobName) {
            runOnUiThread(() -> {
                WebView pv = new WebView(MainActivity.this);
                pv.setWebViewClient(new WebViewClient() {
                    @Override
                    public void onPageFinished(WebView view, String url) {
                        PrintManager pm = (PrintManager) getSystemService(Context.PRINT_SERVICE);
                        if (pm != null) {
                            pm.print(jobName, view.createPrintDocumentAdapter(jobName),
                                    new PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build());
                        }
                    }
                });
                printView = pv;
                pv.loadDataWithBaseURL("file:///android_asset/www/", html, "text/html", "UTF-8", null);
            });
        }

        @JavascriptInterface
        public void openUrl(final String url) {
            runOnUiThread(() -> openUrlNow(url));
        }

        @JavascriptInterface
        public void copy(String text) {
            ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
            if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("Booking", text));
        }

        @JavascriptInterface
        public void setBarColor(final String color) {
            runOnUiThread(() -> {
                try {
                    int c = Color.parseColor(color);
                    if (Build.VERSION.SDK_INT >= 21) {
                        getWindow().setStatusBarColor(c);
                        getWindow().setNavigationBarColor(c);
                    }
                    web.setBackgroundColor(c);
                } catch (IllegalArgumentException e) {
                    // ignore a bad colour
                }
            });
        }
    }
}
