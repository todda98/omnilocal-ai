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
    "weight": "Peso",
    "body_fat": "Massa grassa",
    "workout": "Allenamenti",
    "spo2": "Saturazione SpO2",
    "calories": "Calorie",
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
    recent = database.query_health_records(owner_id=owner_id, since_iso=since_iso, limit=1000)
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
                # Aggrega per giorno per avere una media giornaliera realistica
                daily: Dict[str, float] = {}
                for r in rows:
                    if r.get("value_num") is not None:
                        day = str(r.get("recorded_at") or "")[:10]
                        daily[day] = daily.get(day, 0.0) + float(r["value_num"])
                if daily:
                    latest_day = max(daily.keys())
                    entry["latest_day_total"] = round(daily[latest_day], 0)
                    entry["daily_avg"] = round(sum(daily.values()) / len(daily), 0)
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
    rows = database.query_health_records(owner_id=owner_id, metric_type=mtype, since_iso=since_iso, limit=limit)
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
        for r in rows
    ]
    return {"ok": True, "count": len(compact), "days": days, "records": compact}
