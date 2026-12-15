package ai.omnilocal.phone

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.activity.result.contract.ActivityResultContract
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import java.time.temporal.ChronoUnit

object HealthConnectBridge {
    private val mainHandler = Handler(Looper.getMainLooper())

    @JvmField
    val PERMISSIONS: Set<String> = setOf(
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(SleepSessionRecord::class),
        HealthPermission.getReadPermission(HeartRateRecord::class),
        HealthPermission.getReadPermission(WeightRecord::class),
        HealthPermission.getReadPermission(ExerciseSessionRecord::class),
        HealthPermission.getReadPermission(OxygenSaturationRecord::class),
    )

    @JvmStatic
    fun getSdkStatusName(context: Context): String {
        return try {
            when (HealthConnectClient.getSdkStatus(context)) {
                HealthConnectClient.SDK_AVAILABLE -> "available"
                HealthConnectClient.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED -> "update_required"
                else -> "unavailable"
            }
        } catch (e: Exception) {
            "unavailable"
        }
    }

    @JvmStatic
    fun createPermissionContract(): ActivityResultContract<Set<String>, Set<String>> {
        return PermissionController.createRequestPermissionResultContract()
    }

    interface StatusCallback {
        fun onResult(jsonResult: String)
    }

    interface DataCallback {
        fun onResult(recordsJson: String, errorMsg: String?)
    }

    @JvmStatic
    fun checkStatus(context: Context, callback: StatusCallback) {
        val statusName = getSdkStatusName(context)
        if (statusName != "available") {
            val out = JSONObject()
            out.put("sdkStatus", statusName)
            out.put("hasPermissions", false)
            mainHandler.post { callback.onResult(out.toString()) }
            return
        }
        CoroutineScope(Dispatchers.IO).launch {
            var grantedAll = false
            var grantedCount = 0
            var errStr = ""
            try {
                val client = HealthConnectClient.getOrCreate(context)
                val granted = client.permissionController.getGrantedPermissions()
                grantedCount = granted.intersect(PERMISSIONS).size
                grantedAll = grantedCount > 0 && granted.containsAll(PERMISSIONS)
            } catch (e: Exception) {
                errStr = e.message ?: "error"
            }
            val out = JSONObject()
            out.put("sdkStatus", statusName)
            out.put("hasPermissions", grantedAll)
            out.put("grantedCount", grantedCount)
            out.put("totalCount", PERMISSIONS.size)
            if (errStr.isNotEmpty()) out.put("error", errStr)
            mainHandler.post { callback.onResult(out.toString()) }
        }
    }

    @JvmStatic
    fun readRecordsLastDays(context: Context, days: Int, callback: DataCallback) {
        if (getSdkStatusName(context) != "available") {
            mainHandler.post { callback.onResult("[]", "Health Connect non disponibile o richiede aggiornamento.") }
            return
        }
        val safeDays = days.coerceIn(1, 180)
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val client = HealthConnectClient.getOrCreate(context)
                val end = Instant.now()
                val start = end.minus(safeDays.toLong(), ChronoUnit.DAYS)
                val filter = TimeRangeFilter.between(start, end)
                val arr = JSONArray()

                // 1. Passi
                try {
                    val stepsResp = client.readRecords(ReadRecordsRequest(StepsRecord::class, filter))
                    for (r in stepsResp.records) {
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "steps")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", r.count.toDouble())
                            put("unit", "passi")
                            put("source_uid", r.metadata.id)
                        })
                    }
                } catch (_: SecurityException) {
                }

                // 2. Sonno
                try {
                    val sleepResp = client.readRecords(ReadRecordsRequest(SleepSessionRecord::class, filter))
                    for (r in sleepResp.records) {
                        val mins = Duration.between(r.startTime, r.endTime).toMinutes().toDouble()
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "sleep")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", mins)
                            put("value_text", r.title ?: "Sonno")
                            put("unit", "min")
                            put("source_uid", r.metadata.id)
                        })
                    }
                } catch (_: SecurityException) {
                }

                // 3. Frequenza cardiaca (campionamento max 1 per intervallo)
                try {
                    val hrResp = client.readRecords(ReadRecordsRequest(HeartRateRecord::class, filter))
                    for (r in hrResp.records) {
                        if (r.samples.isNotEmpty()) {
                            val avgBpm = r.samples.map { it.beatsPerMinute }.average()
                            arr.put(JSONObject().apply {
                                put("source", "health_connect")
                                put("metric_type", "heart_rate")
                                put("recorded_at", r.startTime.toString())
                                put("end_at", r.endTime.toString())
                                put("value_num", Math.round(avgBpm * 10.0) / 10.0)
                                put("unit", "bpm")
                                put("source_uid", r.metadata.id)
                            })
                        }
                    }
                } catch (_: SecurityException) {
                }

                // 4. Peso
                try {
                    val weightResp = client.readRecords(ReadRecordsRequest(WeightRecord::class, filter))
                    for (r in weightResp.records) {
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "weight")
                            put("recorded_at", r.time.toString())
                            put("value_num", Math.round(r.weight.inKilograms * 100.0) / 100.0)
                            put("unit", "kg")
                            put("source_uid", r.metadata.id)
                        })
                    }
                } catch (_: SecurityException) {
                }

                // 5. Allenamenti
                try {
                    val exResp = client.readRecords(ReadRecordsRequest(ExerciseSessionRecord::class, filter))
                    for (r in exResp.records) {
                        val mins = Duration.between(r.startTime, r.endTime).toMinutes().toDouble()
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "workout")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", mins)
                            put("value_text", r.title ?: "Allenamento (${r.exerciseType})")
                            put("unit", "min")
                            put("source_uid", r.metadata.id)
                        })
                    }
                } catch (_: SecurityException) {
                }

                // 6. Saturazione SpO2
                try {
                    val spo2Resp = client.readRecords(ReadRecordsRequest(OxygenSaturationRecord::class, filter))
                    for (r in spo2Resp.records) {
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "spo2")
                            put("recorded_at", r.time.toString())
                            put("value_num", r.percentage.value)
                            put("unit", "%")
                            put("source_uid", r.metadata.id)
                        })
                    }
                } catch (_: SecurityException) {
                }

                val jsonOut = arr.toString()
                mainHandler.post { callback.onResult(jsonOut, null) }
            } catch (e: Exception) {
                val msg = e.message ?: "Errore lettura Health Connect"
                mainHandler.post { callback.onResult("[]", msg) }
            }
        }
    }
}
