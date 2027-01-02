# Omniko Android R8 / ProGuard Hardening Rules
# Keeps WebView @JavascriptInterface bridges, Capacitor plugins, WorkManager
# background workers, Health Connect records, and LiteRT-LM native JNI classes
# while shrinking and obfuscating app bytecode in release builds.

# Strip verbose debug logs and source file line info if desired; keep annotations for bridges
-keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod,Exceptions

# Keep WebView @JavascriptInterface methods and bridges
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}
-keep class ai.omnilocal.phone.MainActivity$* {
    @android.webkit.JavascriptInterface <methods>;
}

# Keep Capacitor core and plugin entry points
-keep class com.getcapacitor.** { *; }
-keep @com.getcapacitor.annotation.CapacitorPlugin class * { *; }
-keepclassmembers class * {
    @com.getcapacitor.PluginMethod <methods>;
}

# Keep WorkManager CoroutineWorker / Worker subclasses instantiated via reflection
-keep class * extends androidx.work.ListenableWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}
-keep class ai.omnilocal.phone.HealthSyncWorker { *; }
-keep class ai.omnilocal.phone.NotificationPollWorker { *; }

# Keep Health Connect client & record types (reflection / Parcelable / IPC)
-keep class androidx.health.connect.client.** { *; }
-dontwarn androidx.health.connect.**

# Keep Google AI Edge LiteRT-LM JNI bindings
-keep class com.google.ai.edge.litertlm.** { *; }
-dontwarn com.google.ai.edge.litertlm.**

# Keep Kotlin coroutines metadata & reflection hooks
-keepnames class kotlinx.coroutines.internal.MainDispatcherFactory {}
-keepnames class kotlinx.coroutines.CoroutineExceptionHandler {}
-keepclassmembers class kotlinx.coroutines.** {
    volatile <fields>;
}
