package ai.unsloth.phone;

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
import android.os.Environment;
import android.provider.Settings;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import com.getcapacitor.BridgeActivity;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

public class MainActivity extends BridgeActivity {
    // File chooser per <input type="file"> (tasto allegato in chat, immagini, pairing):
    // senza onShowFileChooser il WebView ignora il tap e il tasto "non fa niente".
    private ValueCallback<Uri[]> mFilePathCallback;
    private static final int FILE_CHOOSER_REQUEST = 4103;

    public class OmniLocalDeviceBridge {
        @JavascriptInterface
        public String getDeviceInfo() {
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

        @JavascriptInterface
        public boolean hasFullStorageAccess() {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                return Environment.isExternalStorageManager();
            }
            return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
        }

        @JavascriptInterface
        public void requestAllAccess() {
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
                        if (Build.VERSION.SDK_INT <= Build.VERSION_CODES.Q) {
                            perms.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
                        }
                    }
                    ActivityCompat.requestPermissions(MainActivity.this, perms.toArray(new String[0]), 1001);

                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R && !Environment.isExternalStorageManager()) {
                        Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                        intent.setData(Uri.parse("package:" + getPackageName()));
                        startActivity(intent);
                    }
                } catch (Exception e) {
                    e.printStackTrace();
                }
            });
        }

        @JavascriptInterface
        public String listPhoneDir(String rawPath) {
            if (!hasFullStorageAccess()) {
                return "{\"error\":\"Permesso archiviazione non ancora concesso. Tocca Concedi Accesso Completo.\"}";
            }
            try {
                File dir = (rawPath == null || rawPath.trim().isEmpty())
                    ? Environment.getExternalStorageDirectory()
                    : new File(rawPath);
                if (!dir.exists() || !dir.isDirectory()) {
                    return "{\"error\":\"Directory non trovata\"}";
                }
                File[] children = dir.listFiles();
                JSONArray arr = new JSONArray();
                if (children != null) {
                    int limit = Math.min(children.length, 150);
                    for (int i = 0; i < limit; i++) {
                        File f = children[i];
                        JSONObject o = new JSONObject();
                        o.put("name", f.getName());
                        o.put("path", f.getAbsolutePath());
                        o.put("isDir", f.isDirectory());
                        o.put("size", f.isDirectory() ? 0 : f.length());
                        arr.put(o);
                    }
                }
                JSONObject res = new JSONObject();
                res.put("path", dir.getAbsolutePath());
                res.put("entries", arr);
                return res.toString();
            } catch (Exception e) {
                return "{\"error\":\"" + e.getMessage() + "\"}";
            }
        }

        @JavascriptInterface
        public String readPhoneFile(String rawPath) {
            if (!hasFullStorageAccess()) {
                return "ERROR: Full storage permission not granted.";
            }
            try {
                File f = new File(rawPath);
                if (!f.exists() || !f.isFile()) return "ERROR: File not found.";
                StringBuilder sb = new StringBuilder();
                try (BufferedReader br = new BufferedReader(new InputStreamReader(new FileInputStream(f), StandardCharsets.UTF_8))) {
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
            return ContextCompat.checkSelfPermission(MainActivity.this, Manifest.permission.RECORD_AUDIO)
                == PackageManager.PERMISSION_GRANTED;
        }

        @JavascriptInterface
        public void requestMicPermission() {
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
                settings.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
                settings.setDomStorageEnabled(true);
                settings.setDatabaseEnabled(true);
                settings.setAllowFileAccess(true);
                settings.setAllowContentAccess(true);
                webView.addJavascriptInterface(new OmniLocalDeviceBridge(), "OmniLocalDevice");

                webView.setWebChromeClient(new WebChromeClient() {
                    @Override
                    public void onPermissionRequest(final PermissionRequest request) {
                        runOnUiThread(() -> request.grant(request.getResources()));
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
                webView.setDownloadListener(new DownloadListener() {
                    @Override
                    public void onDownloadStart(String url, String userAgent, String contentDisposition, String mimetype, long contentLength) {
                        try {
                            Intent i = new Intent(Intent.ACTION_VIEW);
                            i.setData(Uri.parse(url));
                            startActivity(i);
                        } catch (Exception ex) {
                            ex.printStackTrace();
                        }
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
        super.onActivityResult(requestCode, resultCode, data);
    }
}
