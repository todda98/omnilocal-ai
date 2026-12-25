"""
OmniLocal AI - Connettore Samsung Health & Android Health Connect (Fase 3-4).

Supporta due canali complementari 100% locali:
  1. Importazione export ufficiali Samsung Health (archivi .zip, .csv o .json),
     riconoscendo automaticamente l'intestazione metadati di riga 1 tipica di Samsung.
  2. Sincronizzazione diretta via Android Health Connect dall'APK OmniLocal
     (passi, sonno, battito cardiaco, peso, SpO2, allenamenti).
"""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
import zipfile

import database

METRIC_LABELS: Dict[str, str] = {
    "steps": "Passi",
    "sleep": "Sonno",
    "heart_rate": "Frequenza cardiaca",
    "resting_hr": "Battito a riposo",
    "hrv": "HRV (variabilità)",
    "respiratory_rate": "Respirazione",
    "weight": "Peso",
    "body_fat": "Massa grassa",
    "height": "Altezza",
    "workout": "Allenamenti",
    "spo2": "Saturazione SpO2",
    "calories": "Calorie",
    "active_calories": "Calorie attive",
    "total_calories": "Calorie totali",
    "distance": "Distanza",
    "floors": "Piani saliti",
    "hydration": "Idratazione",
    "blood_pressure": "Pressione arteriosa",
    "other": "Altro",
}


def _norm_timestamp(raw: Any) -> str:
    txt = str(raw or "").strip()
    if not txt:
        return ""
    if re.fullmatch(r"\d{10,13}(?:\.\d+)?", txt):
        num = float(txt)
        if num > 1e12:
            num /= 1000.0
        return datetime.fromtimestamp(num, tz=timezone.utc).isoformat()
    # Samsung Health spesso usa "YYYY-MM-DD HH:MM:SS.SSS"
    txt_clean = txt.replace(" ", "T", 1) if re.match(r"^\d{4}-\d{2}-\d{2}\s+\d{2}:", txt) else txt
    if txt_clean.endswith("Z"):
        txt_clean = txt_clean[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(txt_clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return txt[:32]


def _make_uid(metric_type: str, recorded_at: str, extra: str = "") -> str:
    raw = f"{metric_type}|{recorded_at}|{extra}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:16]


def _parse_float(raw: Any) -> Optional[float]:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _detect_samsung_csv_reader(text: str) -> Tuple[Optional[csv.DictReader], str]:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    if len(lines) < 2:
        return None, ""
    first = lines[0]
    hint = first.split(",")[0].strip().lower() if "," in first else ""
    # Samsung Health CSV mette i metadati su riga 1 (es. "com.samsung.shealth.sleep,1,...")
    if hint.startswith("com.samsung.") or len(first.split(",")) < 3:
        if len(lines) < 3:
            return None, hint
        body = "\n".join(lines[1:])
    else:
        body = "\n".join(lines)
    reader = csv.DictReader(io.StringIO(body))
    return reader, hint


def _infer_metric_from_hint_or_cols(hint: str, cols: Iterable[str]) -> str:
    col_set = {c.strip().lower() for c in cols if c}
    low_hint = (hint or "").lower()
    if "pedometer" in low_hint or "step_count" in low_hint or ("step_count" in col_set or "steps" in col_set):
        return "steps"
    if "sleep" in low_hint or "sleep_duration" in col_set or "efficiency" in col_set:
        return "sleep"
    if "heart_rate" in low_hint or "heart_rate" in col_set or "bpm" in col_set:
        return "heart_rate"
    if "weight" in low_hint or "weight" in col_set or "body_fat" in col_set:
        return "weight"
    if "exercise" in low_hint or "workout" in low_hint or "exercise_type" in col_set:
        return "workout"
    if "oxygen" in low_hint or "spo2" in col_set:
        return "spo2"
    if "blood_pressure" in low_hint or "systolic" in col_set:
        return "blood_pressure"
    if "calorie" in low_hint:
        return "calories"
    return "other"


def _pick_first(row: Dict[str, Any], keys: Iterable[str]) -> Any:
    lower_map = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for k in keys:
        v = lower_map.get(k)
        if v is not None and str(v).strip() != "":
            return v
    return None


def parse_samsung_csv_bytes(raw_bytes: bytes, filename: str = "") -> List[Dict[str, Any]]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader, hint = _detect_samsung_csv_reader(text)
    if reader is None or not reader.fieldnames:
        return []
    mtype = _infer_metric_from_hint_or_cols(f"{hint} {filename}", reader.fieldnames)
    records: List[Dict[str, Any]] = []

    for row in reader:
        rec_raw = _pick_first(
            row,
            [
                "start_time",
                "create_time",
                "day_time",
                "update_time",
                "recorded_at",
                "date",
                "timestamp",
                "com.samsung.health.heart_rate.start_time",
                "com.samsung.health.weight.start_time",
                "com.samsung.health.sleep.start_time",
                "com.samsung.health.exercise.start_time",
            ],
        )
        end_raw = _pick_first(row, ["end_time", "end_at"])
        recorded_at = _norm_timestamp(rec_raw)
        if not recorded_at:
            continue
        end_at = _norm_timestamp(end_raw) if end_raw else ""

        val_num: Optional[float] = None
        val_text = ""
        unit = ""
        meta: Dict[str, Any] = {}

        if mtype == "steps":
            val_num = _parse_float(_pick_first(row, ["step_count", "count", "steps", "total_step"]))
            unit = "passi"
            cal = _parse_float(_pick_first(row, ["calorie", "calories"]))
            dist = _parse_float(_pick_first(row, ["distance"]))
            if cal is not None:
                meta["calories"] = cal
            if dist is not None:
                meta["distance_m"] = dist
        elif mtype == "sleep":
            dur_raw = _parse_float(_pick_first(row, ["sleep_duration", "duration", "minutes"]))
            if dur_raw is None and end_at and recorded_at:
                try:
                    t1 = datetime.fromisoformat(recorded_at)
                    t2 = datetime.fromisoformat(end_at)
                    dur_raw = max(0.0, round((t2 - t1).total_seconds() / 60.0, 1))
                except Exception:
                    pass
            # Se Samsung ha salvato millisecondi (> 10000), converti in minuti
            if dur_raw is not None and dur_raw > 10000:
                dur_raw = round(dur_raw / 60000.0, 1)
            val_num = dur_raw
            unit = "min"
            eff = _parse_float(_pick_first(row, ["efficiency", "sleep_score"]))
            if eff is not None:
                meta["efficiency"] = eff
        elif mtype == "heart_rate":
            val_num = _parse_float(_pick_first(row, ["heart_rate", "bpm", "avg", "com.samsung.health.heart_rate.heart_rate"]))
            unit = "bpm"
            hr_min = _parse_float(_pick_first(row, ["min"]))
            hr_max = _parse_float(_pick_first(row, ["max"]))
            if hr_min is not None:
                meta["min"] = hr_min
            if hr_max is not None:
                meta["max"] = hr_max
        elif mtype == "weight":
            val_num = _parse_float(_pick_first(row, ["weight", "com.samsung.health.weight.weight"]))
            unit = "kg"
            bf = _parse_float(_pick_first(row, ["body_fat", "com.samsung.health.weight.body_fat"]))
            if bf is not None:
                meta["body_fat_pct"] = bf
        elif mtype == "workout":
            dur_raw = _parse_float(_pick_first(row, ["duration", "exercise_duration", "minutes"]))
            if dur_raw is not None and dur_raw > 10000:
                dur_raw = round(dur_raw / 60000.0, 1)
            val_num = dur_raw
            unit = "min"
            ex_type = str(_pick_first(row, ["exercise_type", "title", "type", "name"]) or "Allenamento")
            val_text = ex_type
            cal = _parse_float(_pick_first(row, ["calorie", "calories"]))
            if cal is not None:
                meta["calories"] = cal
        elif mtype == "spo2":
            val_num = _parse_float(_pick_first(row, ["spo2", "oxygen_saturation", "value"]))
            unit = "%"
        elif mtype == "blood_pressure":
            sys_v = _parse_float(_pick_first(row, ["systolic"]))
            dia_v = _parse_float(_pick_first(row, ["diastolic"]))
            val_num = sys_v
            if sys_v is not None and dia_v is not None:
                val_text = f"{int(sys_v)}/{int(dia_v)}"
                meta["systolic"] = sys_v
                meta["diastolic"] = dia_v
            unit = "mmHg"
        else:
            val_num = _parse_float(_pick_first(row, ["value", "count", "calorie", "calories"]))
            unit = str(_pick_first(row, ["unit"]) or "")

        if val_num is None and not val_text:
            continue
        records.append({
            "source": "samsung_export",
            "metric_type": mtype,
            "recorded_at": recorded_at,
            "end_at": end_at,
            "value_num": val_num,
            "value_text": val_text,
            "unit": unit,
            "meta": meta,
            "source_uid": _make_uid(mtype, recorded_at, f"{val_num}|{val_text}"),
        })
    return records


def normalize_health_payload_records(items: List[Dict[str, Any]], *, default_source: str = "health_connect") -> List[Dict[str, Any]]:
    """Normalizza record JSON inviati dall'app Android (Health Connect) o import JSON."""
    out: List[Dict[str, Any]] = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        mtype = str(item.get("metric_type") or item.get("type") or "other").strip().lower()
        if mtype not in METRIC_LABELS:
            mtype = "other"
        recorded_at = _norm_timestamp(item.get("recorded_at") or item.get("start_time") or item.get("timestamp"))
        if not recorded_at:
            continue
        end_at = _norm_timestamp(item.get("end_at") or item.get("end_time")) if (item.get("end_at") or item.get("end_time")) else ""
        val_num = _parse_float(item.get("value_num") if item.get("value_num") is not None else item.get("value"))
        val_text = str(item.get("value_text") or item.get("label") or "").strip()
        unit = str(item.get("unit") or "").strip()
        source = str(item.get("source") or default_source).strip() or default_source
        meta = item.get("meta") if isinstance(item.get("meta"), dict) else {}
        suid = str(item.get("source_uid") or "").strip() or _make_uid(mtype, recorded_at, f"{val_num}|{val_text}")
        out.append({
            "source": source,
            "metric_type": mtype,
            "recorded_at": recorded_at,
            "end_at": end_at,
            "value_num": val_num,
            "value_text": val_text,
            "unit": unit,
            "meta": meta,
            "source_uid": suid,
        })
    return out


def import_health_file_bytes(
    raw_bytes: bytes,
    filename: str,
    *,
    owner_id: str = "default",
) -> Dict[str, Any]:
    """Importa un archivio .zip, un .csv Samsung Health o un file .json."""
    fname = (filename or "export.csv").strip()
    lower = fname.lower()
    collected: List[Dict[str, Any]] = []
    files_parsed: List[str] = []
    source_name = "samsung_export"

    if lower.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                inner_low = info.filename.lower()
                if inner_low.endswith(".csv"):
                    data = zf.read(info.filename)
                    parsed = parse_samsung_csv_bytes(data, info.filename)
                    if parsed:
                        collected.extend(parsed)
                        files_parsed.append(info.filename)
                elif inner_low.endswith(".json"):
                    try:
                        obj = json.loads(zf.read(info.filename).decode("utf-8", errors="replace"))
                        items = obj if isinstance(obj, list) else (obj.get("records") if isinstance(obj, dict) else [])
                        if isinstance(items, list):
                            parsed = normalize_health_payload_records(items, default_source="samsung_export")
                            if parsed:
                                collected.extend(parsed)
                                files_parsed.append(info.filename)
                    except Exception:
                        pass
    elif lower.endswith(".json"):
        obj = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        items = obj if isinstance(obj, list) else (obj.get("records") if isinstance(obj, dict) else [])
        if isinstance(items, list):
            source_name = str(obj.get("source") or "health_connect") if isinstance(obj, dict) else "health_connect"
            collected = normalize_health_payload_records(items, default_source=source_name)
            files_parsed.append(fname)
    else:
        collected = parse_samsung_csv_bytes(raw_bytes, fname)
        if collected:
            files_parsed.append(fname)

    by_metric: Dict[str, int] = {}
    for rec in collected:
        mt = rec["metric_type"]
        by_metric[mt] = by_metric.get(mt, 0) + 1

    saved = database.bulk_upsert_health_records(
        collected,
        owner_id=owner_id,
        source=source_name,
        summary={"filename": fname, "files_parsed": files_parsed[:25], "by_metric": by_metric},
    )
    return {
        "ok": True,
        "parsed": len(collected),
        "saved": saved,
        "files_parsed": files_parsed[:25],
        "by_metric": by_metric,
    }


def get_health_summary(*, owner_id: str = "default", days: int = 30) -> Dict[str, Any]:
    days = max(1, min(int(days or 30), 365))
    since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    recent = database.query_health_records(owner_id=owner_id, since_iso=since_iso, limit=5000)
    all_recent = recent if recent else database.query_health_records(owner_id=owner_id, limit=200)

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    sources: set[str] = set()
    for r in all_recent:
        mt = str(r.get("metric_type") or "other")
        grouped.setdefault(mt, []).append(r)
        if r.get("source"):
            sources.add(str(r["source"]))

    metrics_summary: Dict[str, Any] = {}
    for mt, rows in grouped.items():
        nums = [float(r["value_num"]) for r in rows if r.get("value_num") is not None]
        latest = rows[0]
        entry: Dict[str, Any] = {
            "label": METRIC_LABELS.get(mt, mt),
            "count": len(rows),
            "latest_at": latest.get("recorded_at"),
            "latest_value": latest.get("value_num"),
            "latest_text": latest.get("value_text") or "",
            "unit": latest.get("unit") or "",
        }
        if nums:
            entry["avg"] = round(sum(nums) / len(nums), 2)
            entry["min"] = round(min(nums), 2)
            entry["max"] = round(max(nums), 2)
            if mt == "steps":
                # Aggrega per giorno locale dando priorita' ai record aggregati giornalieri (hc_daily_steps_*)
                local_tz = datetime.now().astimezone().tzinfo
                daily_raw: Dict[str, float] = {}
                daily_agg: Dict[str, float] = {}
                for r in rows:
                    if r.get("value_num") is not None:
                        iso_s = str(r.get("recorded_at") or "")
                        try:
                            dt = datetime.fromisoformat(iso_s.replace("Z", "+00:00"))
                            if dt.tzinfo is not None and local_tz is not None:
                                dt = dt.astimezone(local_tz)
                            day = dt.date().isoformat()
                        except Exception:
                            day = iso_s[:10]
                        suid = str(r.get("source_uid") or "")
                        rmeta = r.get("meta") if isinstance(r.get("meta"), dict) else {}
                        if suid.startswith("hc_daily_") or rmeta.get("daily_aggregate"):
                            daily_agg[day] = max(daily_agg.get(day, 0.0), float(r["value_num"]))
                        else:
                            daily_raw[day] = daily_raw.get(day, 0.0) + float(r["value_num"])
                daily_raw.update(daily_agg)
                if daily_raw:
                    latest_day = max(daily_raw.keys())
                    entry["latest_day_total"] = round(daily_raw[latest_day], 0)
                    entry["latest_day"] = latest_day
                    entry["daily_avg"] = round(sum(daily_raw.values()) / len(daily_raw), 0)
        metrics_summary[mt] = entry

    return {
        "ok": True,
        "days": days,
        "total_records": len(all_recent),
        "sources": sorted(sources),
        "metrics": metrics_summary,
    }


def query_health_metrics_for_agent(
    *,
    owner_id: str = "default",
    metric_type: str = "",
    days: int = 14,
    limit: int = 40,
) -> Dict[str, Any]:
    days = max(1, min(int(days or 14), 365))
    since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    mtype = metric_type.strip().lower() or None
    fetch_limit = max(limit, 500) if mtype in (None, "steps", "active_calories", "calories", "distance") else limit
    rows = database.query_health_records(owner_id=owner_id, metric_type=mtype, since_iso=since_iso, limit=fetch_limit)

    # Se esistono totali giornalieri aggregati (hc_daily_*), escludi i micro-campioni grezzi
    # dello stesso giorno/metrica così l'agente vede sempre i totali esatti e non parziali.
    agg_days: set[Tuple[str, str]] = set()
    for r in rows:
        suid = str(r.get("source_uid") or "")
        rmeta = r.get("meta") if isinstance(r.get("meta"), dict) else {}
        if suid.startswith("hc_daily_") or rmeta.get("daily_aggregate"):
            agg_days.add((str(r.get("metric_type") or ""), str(r.get("recorded_at") or "")[:10]))

    filtered: List[Dict[str, Any]] = []
    for r in rows:
        mt = str(r.get("metric_type") or "")
        day = str(r.get("recorded_at") or "")[:10]
        suid = str(r.get("source_uid") or "")
        rmeta = r.get("meta") if isinstance(r.get("meta"), dict) else {}
        is_agg = suid.startswith("hc_daily_") or bool(rmeta.get("daily_aggregate"))
        if not is_agg and (mt, day) in agg_days:
            continue
        filtered.append(r)
        if len(filtered) >= limit:
            break

    compact = [
        {
            "metric": r.get("metric_type"),
            "recorded_at": r.get("recorded_at"),
            "value": r.get("value_num") if r.get("value_num") is not None else r.get("value_text"),
            "unit": r.get("unit"),
            "label": r.get("value_text") or "",
            "source": r.get("source"),
            "meta": r.get("meta") or {},
        }
        for r in filtered
    ]
    return {"ok": True, "count": len(compact), "days": days, "records": compact}


def get_health_dashboard(*, owner_id: str = "default", days: int = 30) -> Dict[str, Any]:
    """Aggrega tutti i dati salute per la Dashboard Salute (passi, sonno con fasi, cuore, SpO2, allenamenti, corpo)."""
    days = max(1, min(int(days or 30), 365))
    since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    rows = database.query_health_records(owner_id=owner_id, since_iso=since_iso, limit=5000)

    daily_steps: Dict[str, float] = {}
    daily_steps_agg: Dict[str, float] = {}
    daily_active_cal: Dict[str, float] = {}
    daily_active_cal_agg: Dict[str, float] = {}
    daily_total_cal: Dict[str, float] = {}
    daily_distance_m: Dict[str, float] = {}
    daily_distance_agg: Dict[str, float] = {}
    daily_floors: Dict[str, float] = {}
    daily_hydration_ml: Dict[str, float] = {}
    sleep_sessions: List[Dict[str, Any]] = []
    heart_by_day: Dict[str, List[float]] = {}
    resting_hr_by_day: Dict[str, List[float]] = {}
    hrv_by_day: Dict[str, List[float]] = {}
    resp_by_day: Dict[str, List[float]] = {}
    spo2_by_day: Dict[str, List[float]] = {}
    workouts: List[Dict[str, Any]] = []
    weights: List[Dict[str, Any]] = []
    body_fats: List[Dict[str, Any]] = []
    heights: List[Dict[str, Any]] = []
    blood_pressures: List[Dict[str, Any]] = []

    local_tz = datetime.now().astimezone().tzinfo

    def _local_day(iso_str: str) -> str:
        if not iso_str:
            return ""
        try:
            dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
            if dt.tzinfo is not None and local_tz is not None:
                dt = dt.astimezone(local_tz)
            return dt.date().isoformat()
        except Exception:
            return iso_str[:10]

    for r in rows:
        mt = str(r.get("metric_type") or "other")
        rec_at = str(r.get("recorded_at") or "")
        day = _local_day(rec_at)
        val = r.get("value_num")
        meta = r.get("meta") if isinstance(r.get("meta"), dict) else {}
        suid = str(r.get("source_uid") or "")
        is_agg = bool(meta.get("daily_aggregate")) or suid.startswith("hc_daily_")

        if mt == "steps" and val is not None and day:
            if is_agg:
                daily_steps_agg[day] = max(daily_steps_agg.get(day, 0.0), float(val))
            else:
                daily_steps[day] = daily_steps.get(day, 0.0) + float(val)
        elif mt in ("active_calories", "calories") and val is not None and day:
            if is_agg:
                daily_active_cal_agg[day] = max(daily_active_cal_agg.get(day, 0.0), float(val))
            else:
                daily_active_cal[day] = daily_active_cal.get(day, 0.0) + float(val)
        elif mt == "total_calories" and val is not None and day:
            daily_total_cal[day] = daily_total_cal.get(day, 0.0) + float(val)
        elif mt == "distance" and val is not None and day:
            if is_agg:
                daily_distance_agg[day] = max(daily_distance_agg.get(day, 0.0), float(val))
            else:
                daily_distance_m[day] = daily_distance_m.get(day, 0.0) + float(val)
        elif mt == "floors" and val is not None and day:
            daily_floors[day] = daily_floors.get(day, 0.0) + float(val)
        elif mt == "hydration" and val is not None and day:
            daily_hydration_ml[day] = daily_hydration_ml.get(day, 0.0) + float(val)
        elif mt == "sleep":
            sleep_sessions.append({
                "recorded_at": rec_at,
                "end_at": r.get("end_at") or "",
                "total_min": round(float(val or 0), 1),
                "title": r.get("value_text") or "Sonno",
                "deep_min": meta.get("deep_min", 0),
                "rem_min": meta.get("rem_min", 0),
                "light_min": meta.get("light_min", 0),
                "awake_min": meta.get("awake_min", 0),
                "efficiency_pct": meta.get("efficiency_pct"),
                "timeline": meta.get("timeline") or [],
            })
        elif mt == "heart_rate" and val is not None and day:
            heart_by_day.setdefault(day, []).append(float(val))
        elif mt == "resting_hr" and val is not None and day:
            resting_hr_by_day.setdefault(day, []).append(float(val))
        elif mt == "hrv" and val is not None and day:
            hrv_by_day.setdefault(day, []).append(float(val))
        elif mt == "respiratory_rate" and val is not None and day:
            resp_by_day.setdefault(day, []).append(float(val))
        elif mt == "spo2" and val is not None and day:
            spo2_by_day.setdefault(day, []).append(float(val))
        elif mt == "workout":
            workouts.append({
                "recorded_at": rec_at,
                "end_at": r.get("end_at") or "",
                "duration_min": round(float(val or 0), 1),
                "title": r.get("value_text") or "Allenamento",
                "exercise_type": meta.get("exercise_type") or r.get("value_text") or "Allenamento",
                "notes": meta.get("notes") or "",
            })
        elif mt == "weight" and val is not None:
            weights.append({"recorded_at": rec_at, "kg": round(float(val), 2)})
        elif mt == "body_fat" and val is not None:
            body_fats.append({"recorded_at": rec_at, "pct": round(float(val), 1)})
        elif mt == "height" and val is not None:
            heights.append({"recorded_at": rec_at, "cm": round(float(val), 1)})
        elif mt == "blood_pressure":
            blood_pressures.append({
                "recorded_at": rec_at,
                "label": r.get("value_text") or "",
                "systolic": meta.get("systolic"),
                "diastolic": meta.get("diastolic"),
            })

    daily_steps.update(daily_steps_agg)
    daily_active_cal.update(daily_active_cal_agg)
    daily_distance_m.update(daily_distance_agg)

    all_days = sorted(
        set(daily_steps.keys())
        | set(daily_active_cal.keys())
        | set(daily_distance_m.keys())
        | set(heart_by_day.keys())
        | set(spo2_by_day.keys())
    )
    daily_activity = [
        {
            "date": d,
            "steps": round(daily_steps.get(d, 0)),
            "active_kcal": round(daily_active_cal.get(d, 0)),
            "total_kcal": round(daily_total_cal.get(d, 0)),
            "distance_km": round(daily_distance_m.get(d, 0) / 1000.0, 2),
            "floors": round(daily_floors.get(d, 0), 1),
            "hydration_ml": round(daily_hydration_ml.get(d, 0)),
        }
        for d in all_days
    ]

    heart_days = sorted(
        set(heart_by_day.keys()) | set(resting_hr_by_day.keys()) | set(hrv_by_day.keys())
    )
    heart_series = [
        {
            "date": d,
            "avg_bpm": round(sum(heart_by_day[d]) / len(heart_by_day[d]), 1) if d in heart_by_day else None,
            "min_bpm": round(min(heart_by_day[d]), 1) if d in heart_by_day else None,
            "max_bpm": round(max(heart_by_day[d]), 1) if d in heart_by_day else None,
            "resting_bpm": round(sum(resting_hr_by_day[d]) / len(resting_hr_by_day[d]), 1) if d in resting_hr_by_day else None,
            "hrv_ms": round(sum(hrv_by_day[d]) / len(hrv_by_day[d]), 1) if d in hrv_by_day else None,
        }
        for d in heart_days
    ]

    spo2_series = [
        {
            "date": d,
            "avg_pct": round(sum(spo2_by_day[d]) / len(spo2_by_day[d]), 1),
            "min_pct": round(min(spo2_by_day[d]), 1),
        }
        for d in sorted(spo2_by_day.keys())
    ]

    latest_w = weights[0]["kg"] if weights else None
    latest_h = heights[0]["cm"] if heights else None
    bmi = round(latest_w / ((latest_h / 100.0) ** 2), 1) if (latest_w and latest_h and latest_h > 0) else None
    last_sync_at = database.get_last_health_sync_at(owner_id=owner_id)

    insights = _compute_whoop_insights(
        daily_activity=daily_activity,
        sleep_sessions=sleep_sessions,
        heart_series=heart_series,
        spo2_series=spo2_series,
        workouts=workouts,
    )
    correlations = compute_health_correlations(
        daily_activity=daily_activity,
        sleep_sessions=sleep_sessions,
        workouts=workouts,
    )

    return {
        "ok": True,
        "days": days,
        "last_sync_at": last_sync_at,
        "summary": get_health_summary(owner_id=owner_id, days=days),
        "insights": insights,
        "correlations": correlations,
        "daily_activity": daily_activity[-days:],
        "sleep_sessions": sleep_sessions[:60],
        "heart_series": heart_series[-days:],
        "spo2_series": spo2_series[-days:],
        "workouts": workouts[:40],
        "body": {
            "weight_kg": latest_w,
            "body_fat_pct": body_fats[0]["pct"] if body_fats else None,
            "height_cm": latest_h,
            "bmi": bmi,
            "weights": weights[:30],
            "blood_pressures": blood_pressures[:15],
        },
    }


def _compute_whoop_insights(
    *,
    daily_activity: List[Dict[str, Any]],
    sleep_sessions: List[Dict[str, Any]],
    heart_series: List[Dict[str, Any]],
    spo2_series: List[Dict[str, Any]],
    workouts: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Calcola Recupero %, Stress stimato, Strain (0-21) e orario sonno consigliato."""
    target_sleep_min = 465  # 7h 45m obiettivo standard recupero
    latest_sleep = sleep_sessions[0] if sleep_sessions else None
    recent_sleeps = sleep_sessions[:7]
    avg_sleep_min = (
        sum(float(s.get("total_min") or 0) for s in recent_sleeps) / len(recent_sleeps)
        if recent_sleeps
        else 0.0
    )

    # 1. Sleep Debt sulle ultime 3 notti
    last_3 = sleep_sessions[:3]
    sleep_debt_min = 0
    if last_3:
        deficit = sum(max(0.0, target_sleep_min - float(s.get("total_min") or 0)) for s in last_3)
        sleep_debt_min = int(round(deficit / len(last_3)))

    # 2. Recovery Score (0-100)
    recovery_parts: List[float] = []
    if latest_sleep and float(latest_sleep.get("total_min") or 0) > 0:
        dur_ratio = min(1.1, float(latest_sleep["total_min"]) / target_sleep_min)
        sleep_score = min(100.0, dur_ratio * 85.0)
        eff = latest_sleep.get("efficiency_pct")
        if eff is not None:
            sleep_score = sleep_score * 0.75 + float(eff) * 0.25
        recovery_parts.append(sleep_score)

    latest_hr = heart_series[-1] if heart_series else None
    resting_vals = [h["resting_bpm"] for h in heart_series if h.get("resting_bpm") is not None]
    min_hr_vals = [h["min_bpm"] for h in heart_series if h.get("min_bpm") is not None]
    hrv_vals = [h["hrv_ms"] for h in heart_series if h.get("hrv_ms") is not None]

    if hrv_vals and latest_hr and latest_hr.get("hrv_ms") is not None:
        base_hrv = sum(hrv_vals) / len(hrv_vals)
        hrv_score = max(25.0, min(100.0, 70.0 + ((float(latest_hr["hrv_ms"]) - base_hrv) / max(1.0, base_hrv)) * 60.0))
        recovery_parts.append(hrv_score)

    if resting_vals and latest_hr and latest_hr.get("resting_bpm") is not None:
        base_rhr = sum(resting_vals) / len(resting_vals)
        rhr_score = max(25.0, min(100.0, 75.0 - (float(latest_hr["resting_bpm"]) - base_rhr) * 4.0))
        recovery_parts.append(rhr_score)
    elif min_hr_vals and latest_hr and latest_hr.get("min_bpm") is not None:
        base_min = sum(min_hr_vals) / len(min_hr_vals)
        min_score = max(30.0, min(95.0, 75.0 - (float(latest_hr["min_bpm"]) - base_min) * 3.0))
        recovery_parts.append(min_score)

    if spo2_series:
        last_spo2 = float(spo2_series[-1]["avg_pct"])
        if last_spo2 >= 96:
            recovery_parts.append(88.0)
        elif last_spo2 >= 94:
            recovery_parts.append(72.0)
        else:
            recovery_parts.append(50.0)

    recovery_score = int(round(sum(recovery_parts) / len(recovery_parts))) if recovery_parts else 68
    recovery_score = max(10, min(99, recovery_score))
    if recovery_score >= 67:
        rec_zone, rec_label = "green", "Ottimo"
    elif recovery_score >= 34:
        rec_zone, rec_label = "yellow", "Moderato"
    else:
        rec_zone, rec_label = "red", "Basso"

    # 3. Stress stimato (0-100) da delta cardiaco, HRV e debito di sonno
    stress_score = 32.0
    stress_basis = "stima da battito e sonno"
    if latest_hr and latest_hr.get("avg_bpm") is not None:
        ref_low = latest_hr.get("resting_bpm") or latest_hr.get("min_bpm") or 60.0
        hr_delta = max(0.0, float(latest_hr["avg_bpm"]) - float(ref_low))
        stress_score = min(92.0, max(12.0, 18.0 + hr_delta * 1.45))
    if latest_hr and latest_hr.get("hrv_ms") is not None and hrv_vals:
        base_hrv = sum(hrv_vals) / len(hrv_vals)
        if float(latest_hr["hrv_ms"]) < base_hrv * 0.85:
            stress_score = min(95.0, stress_score + 15.0)
        stress_basis = "HRV + battito cardiaco"
    if sleep_debt_min > 45:
        stress_score = min(95.0, stress_score + 10.0)
    stress_int = int(round(stress_score))
    stress_level = "Basso" if stress_int < 38 else ("Moderato" if stress_int < 66 else "Alto")

    # 4. Strain / Sforzo giornaliero (scala 0.0 - 21.0 stile WHOOP)
    latest_act = daily_activity[-1] if daily_activity else {}
    steps_today = float(latest_act.get("steps") or 0)
    kcal_today = float(latest_act.get("active_kcal") or 0)
    today_str = str(latest_act.get("date") or "")
    workout_mins_today = sum(
        float(w.get("duration_min") or 0)
        for w in workouts
        if str(w.get("recorded_at") or "")[:10] == today_str
    )
    raw_strain = (steps_today / 1200.0) + (kcal_today / 140.0) + (workout_mins_today / 15.0)
    strain_score = round(max(0.5, min(20.8, raw_strain * 1.45)), 1)
    strain_level = "Leggero" if strain_score < 8 else ("Allenante" if strain_score < 14 else "Intenso")

    # 5. Ora consigliata per andare a letto stasera
    wake_minutes: List[int] = []
    for s in recent_sleeps:
        end_iso = str(s.get("end_at") or "")
        if len(end_iso) >= 16:
            try:
                dt = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
                if dt.tzinfo is not None:
                    dt = dt.astimezone(datetime.now().astimezone().tzinfo)
                wake_minutes.append(dt.hour * 60 + dt.minute)
            except Exception:
                pass
    avg_wake_min = int(round(sum(wake_minutes) / len(wake_minutes))) if wake_minutes else (8 * 60)
    needed_tonight = min(540, target_sleep_min + min(60, sleep_debt_min // 2))
    bed_min = (avg_wake_min - needed_tonight) % (24 * 60)
    # Arrotonda ai 5 minuti
    bed_min = (bed_min // 5) * 5
    bed_hh, bed_mm = divmod(bed_min, 60)
    target_bedtime = f"{bed_hh:02d}:{bed_mm:02d}"
    wake_hh, wake_mm = divmod(avg_wake_min, 60)

    # 6. Consigli pratici personalizzati
    advice: List[str] = []
    if rec_zone == "green":
        advice.append(f"Recupero alto ({recovery_score}%): puoi spingere in palestra o puntare a progressioni di carico.")
    elif rec_zone == "yellow":
        advice.append(f"Recupero intermedio ({recovery_score}%): buon giorno per allenamento tecnico/moderato senza cedimento estremo.")
    else:
        advice.append(f"Recupero basso ({recovery_score}%): privilegia mobilità, camminata leggera e riposo attivo.")

    if sleep_debt_min >= 20:
        advice.append(
            f"Debito di sonno medio di {sleep_debt_min} min nelle ultime notti: punta a {needed_tonight // 60}h {needed_tonight % 60:02d}m andando a letto entro le {target_bedtime}."
        )
    else:
        advice.append(f"Ritmo sonno regolare (media {int(round(avg_sleep_min // 60))}h {int(round(avg_sleep_min % 60)):02d}m): mantieni la finestra intorno alle {target_bedtime}.")

    if stress_int >= 65:
        advice.append("Carico fisiologico/stress elevato: inserisci 10 min di respirazione lenta e riduci caffeina dopo le 15:00.")
    elif steps_today < 6000:
        advice.append(f"Sforzo ancora contenuto ({int(steps_today)} passi): una camminata di 20-30 min aiuta recupero e qualità del sonno.")
    else:
        advice.append(f"Ottimo movimento oggi ({int(steps_today)} passi, {int(kcal_today)} kcal attive): reintegra acqua ed elettroliti.")

    return {
        "recovery": {
            "score": recovery_score,
            "zone": rec_zone,
            "label": rec_label,
            "detail": "Basato su sonno, battito ed efficienza" + (" + HRV" if hrv_vals else ""),
        },
        "stress": {
            "score": stress_int,
            "level": stress_level,
            "detail": stress_basis,
        },
        "strain": {
            "score": strain_score,
            "level": strain_level,
            "detail": f"{int(steps_today)} passi · {int(kcal_today)} kcal attive",
        },
        "bedtime": {
            "target_bedtime": target_bedtime,
            "typical_wake": f"{wake_hh:02d}:{wake_mm:02d}",
            "needed_sleep_min": needed_tonight,
            "sleep_debt_min": sleep_debt_min,
        },
        "daily_advice": advice,
    }


def log_manual_health_metric(
    *,
    owner_id: str = "default",
    metric_type: str,
    value_num: Optional[float] = None,
    value_text: str = "",
    unit: str = "",
    recorded_at: Optional[str] = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Registra rapidamente da chat/voce un parametro salute (idratazione, peso, pressione, sintomo)."""
    mt = (metric_type or "other").strip().lower()
    ts = (recorded_at or "").strip() or datetime.now().astimezone().isoformat()
    default_units = {
        "hydration": "ml",
        "weight": "kg",
        "body_fat": "%",
        "blood_pressure": "mmHg",
        "steps": "passi",
        "active_calories": "kcal",
    }
    resolved_unit = (unit or "").strip() or default_units.get(mt, "")
    uid = _make_uid(mt, ts, f"{value_num}_{value_text}")
    rec = {
        "source": "manual_chat",
        "metric_type": mt,
        "recorded_at": ts,
        "value_num": value_num,
        "value_text": (value_text or "").strip(),
        "unit": resolved_unit,
        "meta": {"notes": notes.strip()} if notes and notes.strip() else {},
        "source_uid": f"manual_{uid}",
    }
    saved = database.bulk_upsert_health_records([rec], owner_id=owner_id, source="manual_chat")
    return {"ok": True, "saved": saved, "record": rec}


def compute_health_correlations(
    *,
    daily_activity: List[Dict[str, Any]],
    sleep_sessions: List[Dict[str, Any]],
    workouts: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Calcola correlazioni reali tra sonno, passi e allenamenti."""
    out: List[Dict[str, Any]] = []
    if not sleep_sessions:
        return out

    sleep_by_wake_day: Dict[str, Dict[str, Any]] = {}
    for s in sleep_sessions:
        end_d = str(s.get("end_at") or s.get("recorded_at") or "")[:10]
        if end_d and end_d not in sleep_by_wake_day:
            sleep_by_wake_day[end_d] = s

    workout_days = {str(w.get("recorded_at") or "")[:10] for w in workouts if w.get("recorded_at")}
    steps_by_day = {str(d.get("date") or ""): float(d.get("steps") or 0) for d in daily_activity}

    # 1. Sonno nei giorni con >= 7500 passi vs < 7500 passi
    high_step_sleep: List[float] = []
    low_step_sleep: List[float] = []
    for day, sl in sleep_by_wake_day.items():
        if day in steps_by_day and steps_by_day[day] > 0:
            dur = float(sl.get("total_min") or 0)
            if dur > 0:
                if steps_by_day[day] >= 7500:
                    high_step_sleep.append(dur)
                else:
                    low_step_sleep.append(dur)
    if high_step_sleep and low_step_sleep:
        avg_hi = round(sum(high_step_sleep) / len(high_step_sleep))
        avg_lo = round(sum(low_step_sleep) / len(low_step_sleep))
        diff = avg_hi - avg_lo
        out.append({
            "id": "steps_sleep",
            "title": "Movimento vs Sonno",
            "detail": (
                f"Nei giorni con almeno 7.500 passi dormi in media {avg_hi // 60}h {avg_hi % 60:02d}m "
                f"contro {avg_lo // 60}h {avg_lo % 60:02d}m nei giorni più sedentari "
                f"({'+' if diff >= 0 else ''}{diff} min)."
            ),
        })

    # 2. Sonno nei giorni di allenamento vs riposo
    wo_sleep: List[float] = []
    rest_sleep: List[float] = []
    for day, sl in sleep_by_wake_day.items():
        dur = float(sl.get("total_min") or 0)
        if dur <= 0:
            continue
        if day in workout_days:
            wo_sleep.append(dur)
        else:
            rest_sleep.append(dur)
    if wo_sleep and rest_sleep:
        avg_w = round(sum(wo_sleep) / len(wo_sleep))
        avg_r = round(sum(rest_sleep) / len(rest_sleep))
        diff = avg_w - avg_r
        out.append({
            "id": "workout_sleep",
            "title": "Allenamenti vs Recupero",
            "detail": (
                f"Dopo i giorni di allenamento la durata media del sonno è {avg_w // 60}h {avg_w % 60:02d}m "
                f"({len(wo_sleep)} notti) vs {avg_r // 60}h {avg_r % 60:02d}m a riposo ({'+' if diff >= 0 else ''}{diff} min)."
            ),
        })

    # 3. Qualità fasi sonno (se presenti)
    staged = [s for s in sleep_sessions if (s.get("deep_min") or 0) > 0 or (s.get("rem_min") or 0) > 0]
    if staged:
        avg_deep = round(sum(float(s.get("deep_min") or 0) for s in staged) / len(staged))
        avg_rem = round(sum(float(s.get("rem_min") or 0) for s in staged) / len(staged))
        out.append({
            "id": "sleep_architecture",
            "title": "Architettura del Sonno",
            "detail": f"Su {len(staged)} notti analizzate: media {avg_deep} min di sonno Profondo e {avg_rem} min di REM.",
        })

    return out


def build_health_report_markdown(*, owner_id: str = "default", days: int = 30) -> Dict[str, Any]:
    """Genera un report Markdown pulito esportabile con riepilogo, Coach e correlazioni."""
    dash = get_health_dashboard(owner_id=owner_id, days=days)
    ins = dash.get("insights") or {}
    rec = ins.get("recovery") or {}
    stress = ins.get("stress") or {}
    strain = ins.get("strain") or {}
    bed = ins.get("bedtime") or {}
    daily = dash.get("daily_activity") or []
    sleeps = dash.get("sleep_sessions") or []
    corrs = dash.get("correlations") or []

    avg_steps = round(sum(d["steps"] for d in daily) / max(1, len([d for d in daily if d["steps"] > 0]))) if daily else 0
    avg_sleep = round(sum(s["total_min"] for s in sleeps) / len(sleeps)) if sleeps else 0

    lines = [
        f"# Report Salute & Sonno ({days} giorni)",
        f"- Generato il: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- Ultimo sync telefono: {dash.get('last_sync_at') or 'N/D'}",
        "",
        "## Stato Coach Oggi",
        f"- **Recupero:** {rec.get('score', '—')}% ({rec.get('label', '')})",
        f"- **Stress stimato:** {stress.get('score', '—')}/100 ({stress.get('level', '')})",
        f"- **Sforzo (Strain):** {strain.get('score', '—')}/21 ({strain.get('level', '')})",
        f"- **A letto entro le:** {bed.get('target_bedtime', '—')} (obiettivo {bed.get('needed_sleep_min', 0) // 60}h {bed.get('needed_sleep_min', 0) % 60:02d}m)",
        "",
        "## Medie del Periodo",
        f"- **Passi medi giornalieri:** {avg_steps:,}".replace(",", "."),
        f"- **Sonno medio:** {avg_sleep // 60}h {avg_sleep % 60:02d}m ({len(sleeps)} notti)",
        f"- **Allenamenti registrati:** {len(dash.get('workouts') or [])}",
    ]
    body = dash.get("body") or {}
    if body.get("weight_kg") is not None:
        lines.append(f"- **Peso attuale:** {body['weight_kg']} kg" + (f" (BMI {body['bmi']})" if body.get("bmi") else ""))

    if corrs:
        lines.append("")
        lines.append("## Correlazioni Rilevate")
        for c in corrs:
            lines.append(f"- **{c['title']}:** {c['detail']}")

    if ins.get("daily_advice"):
        lines.append("")
        lines.append("## Consigli del Giorno")
        for tip in ins["daily_advice"]:
            lines.append(f"- {tip}")

    return {"ok": True, "days": days, "correlations": corrs, "markdown": "\n".join(lines)}
