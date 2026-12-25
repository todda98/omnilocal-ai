package ai.omnilocal.phone

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import org.json.JSONArray
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit

class HealthSyncWorker(
    appContext: Context,
    params: WorkerParameters,
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        val prefs = applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        if (!prefs.getBoolean(KEY_ENABLED, false)) return Result.success()
        val serverUrl = (prefs.getString(KEY_SERVER_URL, "") ?: "").trim().trimEnd('/')
        val apiToken = (prefs.getString(KEY_API_TOKEN, "") ?: "").trim()
        if (serverUrl.isEmpty()) return Result.success()

        if (HealthConnectBridge.getSdkStatusName(applicationContext) != "available") {
            return Result.success()
        }
        return try {
            val client = HealthConnectClient.getOrCreate(applicationContext)
            val granted = client.permissionController.getGrantedPermissions()
            if (granted.intersect(HealthConnectBridge.PERMISSIONS).isEmpty()) {
                return Result.success()
            }
            val recordsJson = HealthConnectBridge.collectRecordsLastDays(applicationContext, 7)
            val recordsArr = JSONArray(recordsJson)
            if (recordsArr.length() == 0) return Result.success()

            val body = JSONObject().apply {
                put("source", "health_connect")
                put("records", recordsArr)
            }.toString()

            val conn = (URL("$serverUrl/api/integrations/health/sync").openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 10000
                readTimeout = 20000
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                if (apiToken.isNotEmpty()) {
                    setRequestProperty("Authorization", "Bearer $apiToken")
                }
            }
            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { it.write(body) }
            val code = conn.responseCode
            conn.disconnect()
            if (code in 200..299) Result.success() else Result.retry()
        } catch (_: Exception) {
            Result.retry()
        }
    }

    companion object {
        private const val PREFS_NAME = "omnilocal_bg_health_sync"
        private const val KEY_SERVER_URL = "server_url"
        private const val KEY_API_TOKEN = "api_token"
        private const val KEY_ENABLED = "enabled"
        private const val WORK_NAME = "omnilocal_health_periodic_sync"

        @JvmStatic
        fun configure(
            context: Context,
            serverUrl: String?,
            apiToken: String?,
            enabled: Boolean,
            intervalMinutes: Int,
        ) {
            val cleanUrl = (serverUrl ?: "").trim().trimEnd('/')
            val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            prefs.edit()
                .putString(KEY_SERVER_URL, cleanUrl)
                .putString(KEY_API_TOKEN, (apiToken ?: "").trim())
                .putBoolean(KEY_ENABLED, enabled && cleanUrl.isNotEmpty())
                .apply()

            val wm = WorkManager.getInstance(context)
            if (!enabled || cleanUrl.isEmpty()) {
                wm.cancelUniqueWork(WORK_NAME)
                return
            }
            val safeMins = intervalMinutes.coerceAtLeast(15).toLong()
            val req = PeriodicWorkRequestBuilder<HealthSyncWorker>(safeMins, TimeUnit.MINUTES)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            wm.enqueueUniquePeriodicWork(WORK_NAME, ExistingPeriodicWorkPolicy.UPDATE, req)
        }
    }
}
