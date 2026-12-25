package ai.omnilocal.phone

import android.content.Context
import android.os.Handler
import android.os.Looper
import androidx.activity.result.contract.ActivityResultContract
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.BloodPressureRecord
import androidx.health.connect.client.records.BodyFatRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.FloorsClimbedRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.HeartRateVariabilityRmssdRecord
import androidx.health.connect.client.records.HeightRecord
import androidx.health.connect.client.records.HydrationRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RespiratoryRateRecord
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.records.TotalCaloriesBurnedRecord
import androidx.health.connect.client.records.WeightRecord
import androidx.health.connect.client.request.AggregateGroupByPeriodRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import java.time.LocalDateTime
import java.time.Period
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlin.reflect.KClass

object HealthConnectBridge {
    private val mainHandler = Handler(Looper.getMainLooper())

    @JvmField
    val PERMISSIONS: Set<String> = setOf(
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(SleepSessionRecord::class),
        HealthPermission.getReadPermission(HeartRateRecord::class),
        HealthPermission.getReadPermission(RestingHeartRateRecord::class),
        HealthPermission.getReadPermission(HeartRateVariabilityRmssdRecord::class),
        HealthPermission.getReadPermission(RespiratoryRateRecord::class),
        HealthPermission.getReadPermission(WeightRecord::class),
        HealthPermission.getReadPermission(BodyFatRecord::class),
        HealthPermission.getReadPermission(HeightRecord::class),
        HealthPermission.getReadPermission(ExerciseSessionRecord::class),
        HealthPermission.getReadPermission(OxygenSaturationRecord::class),
        HealthPermission.getReadPermission(ActiveCaloriesBurnedRecord::class),
        HealthPermission.getReadPermission(TotalCaloriesBurnedRecord::class),
        HealthPermission.getReadPermission(DistanceRecord::class),
        HealthPermission.getReadPermission(FloorsClimbedRecord::class),
        HealthPermission.getReadPermission(HydrationRecord::class),
        HealthPermission.getReadPermission(BloodPressureRecord::class),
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
            var grantedAny = false
            var grantedCount = 0
            var errStr = ""
            try {
                val client = HealthConnectClient.getOrCreate(context)
                val granted = client.permissionController.getGrantedPermissions()
                grantedCount = granted.intersect(PERMISSIONS).size
                grantedAny = grantedCount > 0
            } catch (e: Exception) {
                errStr = e.message ?: "error"
            }
            val out = JSONObject()
            out.put("sdkStatus", statusName)
            out.put("hasPermissions", grantedAny)
            out.put("grantedCount", grantedCount)
            out.put("totalCount", PERMISSIONS.size)
            if (errStr.isNotEmpty()) out.put("error", errStr)
            mainHandler.post { callback.onResult(out.toString()) }
        }
    }

    private suspend fun <T : Record> readAllPaged(
        client: HealthConnectClient,
        recordType: KClass<T>,
        filter: TimeRangeFilter,
        maxPages: Int = 8,
    ): List<T> {
        val collected = mutableListOf<T>()
        var pageToken: String? = null
        var page = 0
        try {
            do {
                val resp = client.readRecords(
                    ReadRecordsRequest(
                        recordType = recordType,
                        timeRangeFilter = filter,
                        pageSize = 1000,
                        pageToken = pageToken,
                    )
                )
                collected.addAll(resp.records)
                pageToken = resp.pageToken
                page++
            } while (pageToken != null && page < maxPages)
        } catch (_: SecurityException) {
        } catch (_: Exception) {
        }
        return collected
    }

    private fun mapSleepStageName(stage: Int): String {
        return when (stage) {
            SleepSessionRecord.STAGE_TYPE_DEEP -> "deep"
            SleepSessionRecord.STAGE_TYPE_REM -> "rem"
            SleepSessionRecord.STAGE_TYPE_LIGHT -> "light"
            SleepSessionRecord.STAGE_TYPE_AWAKE,
            SleepSessionRecord.STAGE_TYPE_AWAKE_IN_BED -> "awake"
            SleepSessionRecord.STAGE_TYPE_OUT_OF_BED -> "out_of_bed"
            SleepSessionRecord.STAGE_TYPE_SLEEPING -> "sleeping"
            else -> "unknown"
        }
    }

    private fun mapExerciseName(type: Int): String {
        return when (type) {
            ExerciseSessionRecord.EXERCISE_TYPE_WALKING -> "Camminata"
            ExerciseSessionRecord.EXERCISE_TYPE_RUNNING,
            ExerciseSessionRecord.EXERCISE_TYPE_RUNNING_TREADMILL -> "Corsa"
            ExerciseSessionRecord.EXERCISE_TYPE_BIKING,
            ExerciseSessionRecord.EXERCISE_TYPE_BIKING_STATIONARY -> "Ciclismo"
            ExerciseSessionRecord.EXERCISE_TYPE_STRENGTH_TRAINING,
            ExerciseSessionRecord.EXERCISE_TYPE_WEIGHTLIFTING -> "Pesi / Forza"
            ExerciseSessionRecord.EXERCISE_TYPE_CALISTHENICS -> "Calisthenics"
            ExerciseSessionRecord.EXERCISE_TYPE_HIGH_INTENSITY_INTERVAL_TRAINING -> "HIIT"
            ExerciseSessionRecord.EXERCISE_TYPE_SWIMMING_POOL,
            ExerciseSessionRecord.EXERCISE_TYPE_SWIMMING_OPEN_WATER -> "Nuoto"
            ExerciseSessionRecord.EXERCISE_TYPE_YOGA -> "Yoga"
            ExerciseSessionRecord.EXERCISE_TYPE_PILATES -> "Pilates"
            ExerciseSessionRecord.EXERCISE_TYPE_HIKING -> "Trekking"
            ExerciseSessionRecord.EXERCISE_TYPE_ELLIPTICAL -> "Ellittica"
            ExerciseSessionRecord.EXERCISE_TYPE_ROWING_MACHINE -> "Vogatore"
            ExerciseSessionRecord.EXERCISE_TYPE_SOCCER -> "Calcio"
            ExerciseSessionRecord.EXERCISE_TYPE_TENNIS -> "Tennis"
            else -> "Allenamento"
        }
    }

    @JvmStatic
    fun readRecordsLastDays(context: Context, days: Int, callback: DataCallback) {
        if (getSdkStatusName(context) != "available") {
            mainHandler.post { callback.onResult("[]", "Health Connect non disponibile o richiede aggiornamento.") }
            return
        }
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val jsonOut = collectRecordsLastDays(context, days)
                mainHandler.post { callback.onResult(jsonOut, null) }
            } catch (e: Exception) {
                val msg = e.message ?: "Errore lettura Health Connect"
                mainHandler.post { callback.onResult("[]", msg) }
            }
        }
    }

    suspend fun collectRecordsLastDays(context: Context, days: Int): String {
        if (getSdkStatusName(context) != "available") return "[]"
        val safeDays = days.coerceIn(1, 180)
        val client = HealthConnectClient.getOrCreate(context)
        val end = Instant.now()
        val start = end.minus(safeDays.toLong(), ChronoUnit.DAYS)
        val filter = TimeRangeFilter.between(start, end)
        val arr = JSONArray()

                // 1. Passi, Calorie Attive e Distanza aggregati per giorno locale
                // (evita doppi conteggi Watch+Telefono e troncamenti su 30g)
                var usedDailyAggregate = false
                try {
                    val zone = ZoneId.systemDefault()
                    val localEnd = LocalDateTime.now(zone)
                    val localStart = localEnd.toLocalDate().minusDays(safeDays.toLong() - 1).atStartOfDay()
                    val aggBuckets = client.aggregateGroupByPeriod(
                        AggregateGroupByPeriodRequest(
                            metrics = setOf(
                                StepsRecord.COUNT_TOTAL,
                                ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL,
                                DistanceRecord.DISTANCE_TOTAL,
                            ),
                            timeRangeFilter = TimeRangeFilter.between(localStart, localEnd),
                            timeRangeSlicer = Period.ofDays(1),
                        )
                    )
                    for (bucket in aggBuckets) {
                        val dayStr = bucket.startTime.toLocalDate().toString()
                        val recIso = bucket.startTime.atZone(zone).toOffsetDateTime().toString()
                        val endIso = bucket.endTime.atZone(zone).toOffsetDateTime().toString()
                        val stepsTotal = bucket.result[StepsRecord.COUNT_TOTAL]
                        if (stepsTotal != null && stepsTotal > 0L) {
                            arr.put(JSONObject().apply {
                                put("source", "health_connect")
                                put("metric_type", "steps")
                                put("recorded_at", recIso)
                                put("end_at", endIso)
                                put("value_num", stepsTotal.toDouble())
                                put("unit", "passi")
                                put("meta", JSONObject().put("daily_aggregate", true))
                                put("source_uid", "hc_daily_steps_$dayStr")
                            })
                        }
                        val kcalTotal = bucket.result[ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL]?.inKilocalories
                        if (kcalTotal != null && kcalTotal > 0.0) {
                            arr.put(JSONObject().apply {
                                put("source", "health_connect")
                                put("metric_type", "active_calories")
                                put("recorded_at", recIso)
                                put("end_at", endIso)
                                put("value_num", Math.round(kcalTotal * 10.0) / 10.0)
                                put("unit", "kcal")
                                put("meta", JSONObject().put("daily_aggregate", true))
                                put("source_uid", "hc_daily_kcal_$dayStr")
                            })
                        }
                        val distTotal = bucket.result[DistanceRecord.DISTANCE_TOTAL]?.inMeters
                        if (distTotal != null && distTotal > 0.0) {
                            arr.put(JSONObject().apply {
                                put("source", "health_connect")
                                put("metric_type", "distance")
                                put("recorded_at", recIso)
                                put("end_at", endIso)
                                put("value_num", Math.round(distTotal * 10.0) / 10.0)
                                put("unit", "m")
                                put("meta", JSONObject().put("daily_aggregate", true))
                                put("source_uid", "hc_daily_dist_$dayStr")
                            })
                        }
                    }
                    usedDailyAggregate = true
                } catch (_: SecurityException) {
                } catch (_: Exception) {
                }

                if (!usedDailyAggregate) {
                    for (r in readAllPaged(client, StepsRecord::class, filter)) {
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
                }

                // 2. Sonno con fasi dettagliate (Deep, REM, Light, Awake)
                for (r in readAllPaged(client, SleepSessionRecord::class, filter)) {
                    val mins = Duration.between(r.startTime, r.endTime).toMinutes().toDouble()
                    var deepMin = 0.0
                    var remMin = 0.0
                    var lightMin = 0.0
                    var awakeMin = 0.0
                    val timeline = JSONArray()
                    for (st in r.stages) {
                        val stMin = Duration.between(st.startTime, st.endTime).toSeconds() / 60.0
                        val stName = mapSleepStageName(st.stage)
                        when (stName) {
                            "deep" -> deepMin += stMin
                            "rem" -> remMin += stMin
                            "light", "sleeping" -> lightMin += stMin
                            "awake", "out_of_bed" -> awakeMin += stMin
                        }
                        timeline.put(JSONObject().apply {
                            put("stage", stName)
                            put("start_at", st.startTime.toString())
                            put("end_at", st.endTime.toString())
                            put("minutes", Math.round(stMin * 10.0) / 10.0)
                        })
                    }
                    val asleepMin = deepMin + remMin + lightMin
                    val effPct = if (mins > 0 && asleepMin > 0) {
                        Math.min(100, Math.round((asleepMin / mins) * 100.0).toInt())
                    } else null
                    val metaObj = JSONObject().apply {
                        put("deep_min", Math.round(deepMin * 10.0) / 10.0)
                        put("rem_min", Math.round(remMin * 10.0) / 10.0)
                        put("light_min", Math.round(lightMin * 10.0) / 10.0)
                        put("awake_min", Math.round(awakeMin * 10.0) / 10.0)
                        if (effPct != null) put("efficiency_pct", effPct)
                        if (timeline.length() > 0) put("timeline", timeline)
                    }
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "sleep")
                        put("recorded_at", r.startTime.toString())
                        put("end_at", r.endTime.toString())
                        put("value_num", mins)
                        put("value_text", r.title ?: "Sonno")
                        put("unit", "min")
                        put("meta", metaObj)
                        put("source_uid", r.metadata.id)
                    })
                }

                // 3. Frequenza cardiaca (avg, min, max)
                for (r in readAllPaged(client, HeartRateRecord::class, filter)) {
                    if (r.samples.isNotEmpty()) {
                        val bpms = r.samples.map { it.beatsPerMinute }
                        val avgBpm = bpms.average()
                        val minBpm = bpms.minOrNull() ?: 0L
                        val maxBpm = bpms.maxOrNull() ?: 0L
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "heart_rate")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", Math.round(avgBpm * 10.0) / 10.0)
                            put("unit", "bpm")
                            put("meta", JSONObject().apply {
                                put("min_bpm", minBpm)
                                put("max_bpm", maxBpm)
                                put("samples", bpms.size)
                            })
                            put("source_uid", r.metadata.id)
                        })
                    }
                }

                // 4. Battito a riposo
                for (r in readAllPaged(client, RestingHeartRateRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "resting_hr")
                        put("recorded_at", r.time.toString())
                        put("value_num", r.beatsPerMinute.toDouble())
                        put("unit", "bpm")
                        put("source_uid", r.metadata.id)
                    })
                }

                // 5. Variabilita' cardiaca (HRV RMSSD)
                for (r in readAllPaged(client, HeartRateVariabilityRmssdRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "hrv")
                        put("recorded_at", r.time.toString())
                        put("value_num", Math.round(r.heartRateVariabilityMillis * 10.0) / 10.0)
                        put("unit", "ms")
                        put("source_uid", r.metadata.id)
                    })
                }

                // 6. Frequenza respiratoria
                for (r in readAllPaged(client, RespiratoryRateRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "respiratory_rate")
                        put("recorded_at", r.time.toString())
                        put("value_num", Math.round(r.rate * 10.0) / 10.0)
                        put("unit", "atti/min")
                        put("source_uid", r.metadata.id)
                    })
                }

                // 7. Peso, Massa Grassa, Altezza
                for (r in readAllPaged(client, WeightRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "weight")
                        put("recorded_at", r.time.toString())
                        put("value_num", Math.round(r.weight.inKilograms * 100.0) / 100.0)
                        put("unit", "kg")
                        put("source_uid", r.metadata.id)
                    })
                }
                for (r in readAllPaged(client, BodyFatRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "body_fat")
                        put("recorded_at", r.time.toString())
                        put("value_num", Math.round(r.percentage.value * 10.0) / 10.0)
                        put("unit", "%")
                        put("source_uid", r.metadata.id)
                    })
                }
                for (r in readAllPaged(client, HeightRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "height")
                        put("recorded_at", r.time.toString())
                        put("value_num", Math.round(r.height.inMeters * 1000.0) / 10.0)
                        put("unit", "cm")
                        put("source_uid", r.metadata.id)
                    })
                }

                // 8. Allenamenti
                for (r in readAllPaged(client, ExerciseSessionRecord::class, filter)) {
                    val mins = Duration.between(r.startTime, r.endTime).toMinutes().toDouble()
                    val exLabel = r.title?.takeIf { it.isNotBlank() } ?: mapExerciseName(r.exerciseType)
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "workout")
                        put("recorded_at", r.startTime.toString())
                        put("end_at", r.endTime.toString())
                        put("value_num", mins)
                        put("value_text", exLabel)
                        put("unit", "min")
                        put("meta", JSONObject().apply {
                            put("exercise_type", mapExerciseName(r.exerciseType))
                            if (!r.notes.isNullOrBlank()) put("notes", r.notes)
                        })
                        put("source_uid", r.metadata.id)
                    })
                }

                // 9. Saturazione SpO2
                for (r in readAllPaged(client, OxygenSaturationRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "spo2")
                        put("recorded_at", r.time.toString())
                        put("value_num", r.percentage.value)
                        put("unit", "%")
                        put("source_uid", r.metadata.id)
                    })
                }

                // 10. Calorie totali, Piani, Idratazione, Pressione (e fallback raw se aggregato non disponibile)
                if (!usedDailyAggregate) {
                    for (r in readAllPaged(client, ActiveCaloriesBurnedRecord::class, filter)) {
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "active_calories")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", Math.round(r.energy.inKilocalories * 10.0) / 10.0)
                            put("unit", "kcal")
                            put("source_uid", r.metadata.id)
                        })
                    }
                    for (r in readAllPaged(client, DistanceRecord::class, filter)) {
                        arr.put(JSONObject().apply {
                            put("source", "health_connect")
                            put("metric_type", "distance")
                            put("recorded_at", r.startTime.toString())
                            put("end_at", r.endTime.toString())
                            put("value_num", Math.round(r.distance.inMeters * 10.0) / 10.0)
                            put("unit", "m")
                            put("source_uid", r.metadata.id)
                        })
                    }
                }
                for (r in readAllPaged(client, TotalCaloriesBurnedRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "total_calories")
                        put("recorded_at", r.startTime.toString())
                        put("end_at", r.endTime.toString())
                        put("value_num", Math.round(r.energy.inKilocalories * 10.0) / 10.0)
                        put("unit", "kcal")
                        put("source_uid", r.metadata.id)
                    })
                }
                for (r in readAllPaged(client, FloorsClimbedRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "floors")
                        put("recorded_at", r.startTime.toString())
                        put("end_at", r.endTime.toString())
                        put("value_num", Math.round(r.floors * 10.0) / 10.0)
                        put("unit", "piani")
                        put("source_uid", r.metadata.id)
                    })
                }
                for (r in readAllPaged(client, HydrationRecord::class, filter)) {
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "hydration")
                        put("recorded_at", r.startTime.toString())
                        put("end_at", r.endTime.toString())
                        put("value_num", Math.round(r.volume.inLiters * 1000.0))
                        put("unit", "ml")
                        put("source_uid", r.metadata.id)
                    })
                }
                for (r in readAllPaged(client, BloodPressureRecord::class, filter)) {
                    val sys = Math.round(r.systolic.inMillimetersOfMercury)
                    val dia = Math.round(r.diastolic.inMillimetersOfMercury)
                    arr.put(JSONObject().apply {
                        put("source", "health_connect")
                        put("metric_type", "blood_pressure")
                        put("recorded_at", r.time.toString())
                        put("value_num", sys.toDouble())
                        put("value_text", "$sys/$dia")
                        put("unit", "mmHg")
                        put("meta", JSONObject().apply {
                            put("systolic", sys)
                            put("diastolic", dia)
                        })
                        put("source_uid", r.metadata.id)
                    })
                }

                return arr.toString()
    }
}
