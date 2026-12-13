package ai.omnilocal.phone;

import android.Manifest;
import android.app.ActivityManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.database.Cursor;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.BridgeActivity;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONObject;

/**
 * Activity principale (spec Fase 1.2 — hardening WebView/bridge):
 *  - ogni metodo @JavascriptInterface sensibile verifica che la pagina corrente
 *    sia l'origine locale dell'app (http://localhost): nessun sito remoto può
 *    chiamare il bridge ed esfiltrare dati del telefono;
 *  - onPermissionRequest concede alla WebView solo audio/video e solo se il
 *    permesso Android runtime è già stato concesso dall'utente;
 *  - i link esterni aprono il browser di sistema (mai dentro la WebView);
 *  - l'accesso ai file passa dallo Storage Access Framework: l'utente sceglie
 *    esplicitamente i documenti via system picker (niente MANAGE_EXTERNAL_STORAGE).
 */
public class MainActivity extends BridgeActivity {
    // File chooser per <input type="file"> (tasto allegato in chat, immagini, pairing):
    // senza onShowFileChooser il WebView ignora il tap e il tasto "non fa niente".
    private ValueCallback<Uri[]> mFilePathCallback;
    private static final int FILE_CHOOSER_REQUEST = 4103;
    // SAF: selettore documenti per il bridge JS (ACTION_OPEN_DOCUMENT).
    private static final int DOCUMENT_PICKER_REQUEST = 4104;
    private String mPendingDocumentMime = "*/*";

    /** True solo per l'origine locale dell'app Capacitor (http(s)://localhost). */
    private boolean isTrustedOrigin() {
        try {
            WebView webView = getBridge().getWebView();
            if (webView == null) return false;
            String url = webView.getUrl();
            if (url == null) return false;
            Uri uri = Uri.parse(url);
            String host = uri.getHost();
            return "localhost".equalsIgnoreCase(host) || "127.0.0.1".equalsIgnoreCase(host);
        } catch (Exception e) {
            return false;
        }
    }

    private boolean isLocalUrl(String url) {
        if (url == null) return true;
        try {
            Uri uri = Uri.parse(url);
            String scheme = uri.getScheme();
            if (scheme == null) return true; // es. "mailto:" gestito sotto
            if (!scheme.startsWith("http") && !scheme.startsWith("https")) {
                // file:, about:, data:, blob:, javascript: restano nell'app
                return true;
            }
            String host = uri.getHost();
            return host == null || "localhost".equalsIgnoreCase(host) || "127.0.0.1".equalsIgnoreCase(host);
        } catch (Exception e) {
            return true;
        }
    }

    public class OmniLocalDeviceBridge {
        @JavascriptInterface
        public String getDeviceInfo() {
            if (!isTrustedOrigin()) return "{}";
            try {
                JSONObject info = new JSONObject();
                info.put("manufacturer", Build.MANUFACTURER);
                info.put("brand", Build.BRAND);
                info.put("model", Build.MODEL);
                info.put("device", Build.DEVICE);
                info.put("hardware", Build.HARDWARE);
                info.put("androidVersion", Build.VERSION.RELEASE);
                info.put("sdkInt", Build.VERSION.SDK_INT);
                info.put("fullStorageAccess", hasFullStorageAccess());
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
                    info.put("socModel", Build.SOC_MODEL);
                }
                ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
                if (am != null) {
                    ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
                    am.getMemoryInfo(mi);
                    info.put("totalRamGb", Math.round((mi.totalMem / (1024.0 * 1024.0 * 1024.0)) * 10.0) / 10.0);
                    info.put("availRamGb", Math.round((mi.availMem / (1024.0 * 1024.0 * 1024.0)) * 10.0) / 10.0);
                }
                return info.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        /**
         * Permesso "archiviazione" nel modello moderno: lettura media conceduta
         * dall'utente (READ_MEDIA_* su API 33+, READ_EXTERNAL_STORAGE sotto).
         * Non più MANAGE_EXTERNAL_STORAGE (spec Fase 1.2/2.3).
         */
        @JavascriptInterface
        public boolean hasFullStorageAccess() {
            if (!isTrustedOrigin()) return false;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.READ_MEDIA_IMAGES)
                    == PackageManager.PERMISSION_GRANTED;
            }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.READ_EXTERNAL_STORAGE)
                    == PackageManager.PERMISSION_GRANTED;
            }
            return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
        }

        /** Richiede i permessi runtime strettamente necessari (camera, microfono, media). */
        @JavascriptInterface
        public void requestAllAccess() {
            if (!isTrustedOrigin()) return;
            runOnUiThread(() -> {
                try {
                    List<String> perms = new ArrayList<>();
                    perms.add(Manifest.permission.CAMERA);
                    perms.add(Manifest.permission.RECORD_AUDIO);
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                        perms.add(Manifest.permission.READ_MEDIA_IMAGES);
                        perms.add(Manifest.permission.READ_MEDIA_VIDEO);
                        perms.add(Manifest.permission.READ_MEDIA_AUDIO);
                    } else {
                        perms.add(Manifest.permission.READ_EXTERNAL_STORAGE);
                    }
                    ActivityCompat.requestPermissions(MainActivity.this, perms.toArray(new String[0]), 1001);
                } catch (Exception e) {
                    e.printStackTrace();
                }
            });
        }

        /**
         * SAF (spec Fase 1.2): apre il system picker; l'utente sceglie un documento
         * e l'app ottiene il permesso su QUELLO specifico URI (persistente).
         * Sostituisce listPhoneDir/readPhoneFile su path arbitrari.
         */
        @JavascriptInterface
        public void openDocumentPicker(String mime) {
            if (!isTrustedOrigin()) return;
            runOnUiThread(() -> {
                try {
                    mPendingDocumentMime = (mime == null || mime.trim().isEmpty()) ? "*/*" : mime.trim();
                    Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType(mPendingDocumentMime);
                    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION
                        | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                    startActivityForResult(intent, DOCUMENT_PICKER_REQUEST);
                } catch (Exception e) {
                    e.printStackTrace();
                }
            });
        }

        /** Legge un documento precedentemente scelto dall'utente via SAF (max ~14k caratteri). */
        @JavascriptInterface
        public String readPickedDocument(String uriString) {
            if (!isTrustedOrigin()) return "ERROR: origine non attendibile.";
            if (uriString == null || uriString.trim().isEmpty()) return "ERROR: URI mancante.";
            try {
                Uri uri = Uri.parse(uriString);
                try {
                    final int takeFlags = Intent.FLAG_GRANT_READ_URI_PERMISSION;
                    getContentResolver().takePersistableUriPermission(uri, takeFlags);
                } catch (SecurityException ignored) {
                    // permesso già persistito o non persistibile: la lettura sotto funziona comunque
                }
                StringBuilder sb = new StringBuilder();
                try (BufferedReader br = new BufferedReader(
                        new InputStreamReader(getContentResolver().openInputStream(uri), StandardCharsets.UTF_8))) {
                    String line;
                    int chars = 0;
                    while ((line = br.readLine()) != null && chars < 14000) {
                        sb.append(line).append("\n");
                        chars += line.length() + 1;
                    }
                }
                return sb.toString();
            } catch (Exception e) {
                return "ERROR: " + e.getMessage();
            }
        }

        @JavascriptInterface
        public boolean hasMicPermission() {
            if (!isTrustedOrigin()) return false;
            return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.RECORD_AUDIO)
                == PackageManager.PERMISSION_GRANTED;
        }

        @JavascriptInterface
        public void requestMicPermission() {
            if (!isTrustedOrigin()) return;
            runOnUiThread(() -> {
                try {
                    ActivityCompat.requestPermissions(
                        MainActivity.this,
                        new String[]{Manifest.permission.RECORD_AUDIO},
                        1002);
                } catch (Exception e) {
                    e.printStackTrace();
                }
            });
        }

        @JavascriptInterface
        public boolean copyText(String text) {
            if (!isTrustedOrigin()) return false;
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm == null) return false;
                cm.setPrimaryClip(ClipData.newPlainText("OmniLocal", text == null ? "" : text));
                return true;
            } catch (Exception e) {
                return false;
            }
        }
    }

    @Override
    public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            WebView webView = getBridge().getWebView();
            if (webView != null) {
                WebSettings settings = webView.getSettings();
                // La pagina dell'app è sempre http(s)://localhost: non serve contenuto misto.
                settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
                settings.setDomStorageEnabled(true);
                settings.setDatabaseEnabled(true);
                settings.setAllowFileAccess(true);
                settings.setAllowContentAccess(true);
                webView.addJavascriptInterface(new OmniLocalDeviceBridge(), "OmniLocalDevice");

                // Link esterni (es. fonti web in chat) -> browser di sistema, mai dentro la WebView.
                webView.setWebViewClient(new WebViewClient() {
                    @Override
                    public boolean shouldOverrideUrlLoading(WebView view, String url) {
                        if (isLocalUrl(url)) return false;
                        try {
                            Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                            startActivity(i);
                        } catch (Exception ex) {
                            ex.printStackTrace();
                        }
                        return true;
                    }

                    @Override
                    public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                        return shouldOverrideUrlLoading(view, request.getUrl().toString());
                    }
                });

                webView.setWebChromeClient(new WebChromeClient() {
                    @Override
                    public void onPermissionRequest(final PermissionRequest request) {
                        // Spec Fase 1.2: mai concedere alla WebView risorse da un'origine remota;
                        // solo audio/video e solo con permesso runtime già concesso.
                        if (!isTrustedOrigin()) {
                            request.deny();
                            return;
                        }
                        runOnUiThread(() -> {
                            List<String> allowed = new ArrayList<>();
                            for (String resource : request.getResources()) {
                                if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) {
                                    if (ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.RECORD_AUDIO)
                                        == PackageManager.PERMISSION_GRANTED) {
                                        allowed.add(resource);
                                    }
                                } else if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource)) {
                                    if (ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.CAMERA)
                                        == PackageManager.PERMISSION_GRANTED) {
                                        allowed.add(resource);
                                    }
                                }
                            }
                            if (allowed.isEmpty()) {
                                request.deny();
                                return;
                            }
                            request.grant(allowed.toArray(new String[0]));
                        });
                    }

                    @Override
                    public boolean onShowFileChooser(final WebView view, final ValueCallback<Uri[]> callback, final FileChooserParams params) {
                        if (mFilePathCallback != null) {
                            mFilePathCallback.onReceiveValue(null);
                        }
                        mFilePathCallback = callback;
                        try {
                            Intent contentSelectionIntent = new Intent(Intent.ACTION_GET_CONTENT);
                            contentSelectionIntent.addCategory(Intent.CATEGORY_OPENABLE);
                            String mime = "*/*";
                            String[] accepts = params.getAcceptTypes();
                            if (accepts != null && accepts.length > 0 && accepts[0] != null && !accepts[0].isEmpty()) {
                                mime = accepts[0];
                            }
                            contentSelectionIntent.setType(mime);
                            if (params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) {
                                contentSelectionIntent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                            }
                            Intent chooser = Intent.createChooser(contentSelectionIntent, "Scegli file");
                            startActivityForResult(chooser, FILE_CHOOSER_REQUEST);
                        } catch (Exception e) {
                            e.printStackTrace();
                            mFilePathCallback = null;
                            return false;
                        }
                        return true;
                    }
                });

                // Abilita il download dei file (es. APK) aprendo il download manager / browser di sistema
                webView.setDownloadListener((url, userAgent, contentDisposition, mimetype, contentLength) -> {
                    try {
                        Intent i = new Intent(Intent.ACTION_VIEW);
                        i.setData(Uri.parse(url));
                        startActivity(i);
                    } catch (Exception ex) {
                        ex.printStackTrace();
                    }
                });
            }
        } catch (Exception e) {
            e.printStackTrace();
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        if (requestCode == FILE_CHOOSER_REQUEST) {
            Uri[] results = null;
            if (resultCode == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int n = data.getClipData().getItemCount();
                    results = new Uri[n];
                    for (int i = 0; i < n; i++) {
                        results[i] = data.getClipData().getItemAt(i).getUri();
                    }
                } else if (data.getDataString() != null) {
                    results = new Uri[]{ Uri.parse(data.getDataString()) };
                }
            }
            if (mFilePathCallback != null) {
                mFilePathCallback.onReceiveValue(results);
                mFilePathCallback = null;
            }
            return;
        }
        if (requestCode == DOCUMENT_PICKER_REQUEST) {
            if (resultCode == RESULT_OK && data != null && data.getData() != null) {
                final String uriString = data.getData().toString();
                try {
                    WebView webView = getBridge().getWebView();
                    if (webView != null) {
                        final String js = "window.__omniLocalDocumentPicked && window.__omniLocalDocumentPicked("
                            + JSONObject.quote(uriString) + ");";
                        webView.post(() -> webView.evaluateJavascript(js, null));
                    }
                } catch (Exception e) {
                    e.printStackTrace();
                }
            }
            return;
        }
        super.onActivityResult(requestCode, resultCode, data);
    }
}