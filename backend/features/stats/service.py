"""Aggregazione attività LLM e storico risorse per la Dashboard."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List

from . import collector
from . import repository as repo

MAX_HEATMAP_DAYS = 366
MAX_RESOURCE_POINTS = 360


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _parse_ts(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        text = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _json_obj(value: Any) -> Any:
    if not value:
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return None


def _day_key(value: Any) -> str:
    dt = _parse_ts(value)
    return dt.date().isoformat() if dt else str(value or "")[:10]


def get_activity(owner_id: str = "default", days: int = 365) -> Dict[str, Any]:
    days = max(7, min(int(days or 365), MAX_HEATMAP_DAYS))
    today = _today()
    start = today - timedelta(days=days - 1)
    since = start.isoformat()

    by_day: Dict[str, Dict[str, Any]] = {}
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        by_day[d] = {
            "date": d, "tokens": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "messages": 0, "agent_runs": 0, "tool_calls": 0, "duration_s": 0.0,
        }

    models: Dict[str, Dict[str, Any]] = defaultdict(lambda: {"model": "Sconosciuto", "tokens": 0, "messages": 0})
    total_prompt = 0
    total_completion = 0
    total_messages = 0
    total_tool_calls = 0
    total_duration = 0.0
    speed_samples: List[float] = []
    api_prompt = 0
    api_completion = 0
    api_calls = 0

    # 1) Attività chat: i messaggi assistant contengono già la telemetria token.
    for msg in repo.list_assistant_messages(owner_id, since):
        day = _day_key(msg.get("created_at"))
        bucket = by_day.get(day)
        if not bucket:
            continue
        tel = _json_obj(msg.get("telemetry")) or {}
        if not isinstance(tel, dict):
            tel = {}
        prompt = int(tel.get("prompt_tokens") or 0)
        completion = int(tel.get("completion_tokens") or 0)
        duration_s = float(tel.get("duration_s") or 0)
        tps = float(tel.get("tokens_per_sec") or 0)
        if tps > 0:
            speed_samples.append(tps)
        tools = _json_obj(msg.get("tool_events"))
        tool_count = len(tools) if isinstance(tools, list) else 0
        model = str(msg.get("model") or "Sconosciuto")

        bucket["prompt_tokens"] += prompt
        bucket["completion_tokens"] += completion
        bucket["tokens"] += prompt + completion
        bucket["messages"] += 1
        bucket["tool_calls"] += tool_count
        bucket["duration_s"] += duration_s

        total_prompt += prompt
        total_completion += completion
        total_messages += 1
        total_tool_calls += tool_count
        total_duration += duration_s

        m = models[model]
        m["model"] = model
        m["tokens"] += prompt + completion
        m["messages"] += 1

    # 2) Eventuale log esplicito (agenti/API) non già contato nei messaggi.
    for row in repo.list_usage(owner_id, since):
        day = _day_key(row.get("created_at"))
        bucket = by_day.get(day)
        if not bucket:
            continue
        prompt = int(row.get("prompt_tokens") or 0)
        completion = int(row.get("completion_tokens") or 0)
        if not (prompt or completion):
            continue
        bucket["prompt_tokens"] += prompt
        bucket["completion_tokens"] += completion
        bucket["tokens"] += prompt + completion
        total_prompt += prompt
        total_completion += completion
        model = str(row.get("model") or "Sconosciuto")
        is_local_provider_usage = model.startswith("advisor:local:") or model.startswith("advisor:strata:")
        if not is_local_provider_usage:
            api_prompt += prompt
            api_completion += completion
            api_calls += 1
        total_duration += float(row.get("duration_ms") or 0) / 1000.0
        m = models[model]
        m["model"] = model
        m["tokens"] += prompt + completion
        m["messages"] += 1

    # 3) Esecuzioni agenti programmati (per ora senza distinzione owner).
    total_agent_runs = 0
    for run in repo.list_agent_runs(since):
        day = _day_key(run.get("started_at"))
        bucket = by_day.get(day)
        if not bucket:
            continue
        bucket["agent_runs"] += 1
        total_agent_runs += 1

    day_list = [by_day[(start + timedelta(days=i)).isoformat()] for i in range(days)]
    active_days = sum(1 for d in day_list if d["tokens"] > 0 or d["messages"] > 0 or d["agent_runs"] > 0)
    max_day_tokens = max((d["tokens"] for d in day_list), default=0)

    top_models = sorted(models.values(), key=lambda m: (m["tokens"], m["messages"]), reverse=True)[:6]
    for item in day_list:
        item["duration_s"] = round(item["duration_s"], 2)

    return {
        "range_days": days,
        "start_date": start.isoformat(),
        "end_date": today.isoformat(),
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_prompt + total_completion,
        "api_prompt_tokens": api_prompt,
        "api_completion_tokens": api_completion,
        "api_tokens": api_prompt + api_completion,
        "api_calls": api_calls,
        "total_messages": total_messages,
        "total_agent_runs": total_agent_runs,
        "total_tool_calls": total_tool_calls,
        "total_duration_s": round(total_duration, 1),
        "avg_tokens_per_sec": round(sum(speed_samples) / len(speed_samples), 1) if speed_samples else 0,
        "active_days": active_days,
        "max_day_tokens": max_day_tokens,
        "by_day": day_list,
        "top_models": top_models,
    }


def _sample_to_resource(sample: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "cpu_pct": float(sample.get("cpu_pct") or 0),
        "ram_used_mb": float(sample.get("ram_used_mb") or 0),
        "ram_total_mb": float(sample.get("ram_total_mb") or 0),
        "disk_used_gb": float(sample.get("disk_used_gb") or 0),
        "disk_total_gb": float(sample.get("disk_total_gb") or 0),
        "gpu_used_mb": float(sample.get("gpu_used_mb") or 0),
        "gpu_total_mb": float(sample.get("gpu_total_mb") or 0),
        "gpu_temp_c": float(sample.get("gpu_temp_c") or 0),
        "gpu_util_pct": float(sample.get("gpu_util_pct") or 0),
        "created_at": sample.get("created_at") or "",
    }


def _downsample(samples: List[Dict[str, Any]], max_points: int = MAX_RESOURCE_POINTS) -> List[Dict[str, Any]]:
    if len(samples) <= max_points:
        return samples
    step = len(samples) / float(max_points)
    return [samples[min(len(samples) - 1, int(i * step))] for i in range(max_points)]


def get_resources(owner_id: str = "default", hours: int = 24) -> Dict[str, Any]:
    hours = max(1, min(int(hours or 24), 24 * 30))
    now = datetime.now(timezone.utc)
    since_iso = (now - timedelta(hours=hours)).isoformat()

    latest = repo.latest_resource_sample()
    latest_dt = _parse_ts(latest.get("created_at")) if latest else None
    if latest is None or latest_dt is None or (now - latest_dt).total_seconds() > 20:
        live = collector.sample_once(cpu_interval=0.1)
        latest = live

    samples = repo.list_resource_samples(since_iso)
    if not samples:
        samples = [latest]
    history = _downsample([_sample_to_resource(s) for s in samples])

    def _avg(key: str) -> float:
        return round(sum(float(s.get(key) or 0) for s in samples) / max(1, len(samples)), 1)

    def _max(key: str) -> float:
        return round(max((float(s.get(key) or 0) for s in samples), default=0), 1)

    return {
        "current": _sample_to_resource(latest),
        "history": history,
        "hours": hours,
        "points": len(history),
        "retention_days": collector.RETENTION_DAYS,
        "max": {
            "cpu_pct": _max("cpu_pct"),
            "ram_used_mb": _max("ram_used_mb"),
            "gpu_used_mb": _max("gpu_used_mb"),
            "gpu_temp_c": _max("gpu_temp_c"),
            "gpu_util_pct": _max("gpu_util_pct"),
        },
        "avg": {
            "cpu_pct": _avg("cpu_pct"),
            "ram_used_mb": _avg("ram_used_mb"),
            "gpu_used_mb": _avg("gpu_used_mb"),
            "gpu_temp_c": _avg("gpu_temp_c"),
            "gpu_util_pct": _avg("gpu_util_pct"),
        },
    }


def record_usage(owner_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    return repo.insert_usage(owner_id, data)
