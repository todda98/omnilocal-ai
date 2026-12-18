"""Campionamento periodico delle risorse del server (CPU, RAM, disco, GPU)."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import psutil

from . import repository as repo

logger = logging.getLogger("omnilocal.stats")

RETENTION_DAYS = 30
DEFAULT_INTERVAL_S = 15

_sampler_thread: threading.Thread | None = None
_sampler_lock = threading.Lock()
_stop_event = threading.Event()
_sample_counter = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sample_once(cpu_interval: float | None = None) -> Dict[str, Any]:
    """Legge le risorse correnti e salva un campione."""
    global _sample_counter
    try:
        cpu = float(psutil.cpu_percent(interval=cpu_interval))
    except Exception:
        cpu = 0.0
    try:
        vm = psutil.virtual_memory()
        ram_used = float(vm.used) / (1024 * 1024)
        ram_total = float(vm.total) / (1024 * 1024)
    except Exception:
        ram_used = ram_total = 0.0
    try:
        root = Path.home().anchor or "/"
        du = psutil.disk_usage(root)
        disk_used = float(du.used) / (1024 ** 3)
        disk_total = float(du.total) / (1024 ** 3)
    except Exception:
        disk_used = disk_total = 0.0
    gpu_used = gpu_total = gpu_temp = gpu_util = 0.0
    try:
        from server_core import get_gpu_status
        gpu = get_gpu_status()
        gpu_used = float(gpu.get("memory_used_mb") or 0)
        gpu_total = float(gpu.get("memory_total_mb") or 0)
        gpu_temp = float(gpu.get("temp_c") or 0)
        gpu_util = float(gpu.get("utilization_pct") or 0)
    except Exception:
        pass
    sample = {
        "cpu_pct": round(cpu, 1),
        "ram_used_mb": round(ram_used, 1),
        "ram_total_mb": round(ram_total, 1),
        "disk_used_gb": round(disk_used, 2),
        "disk_total_gb": round(disk_total, 2),
        "gpu_used_mb": round(gpu_used, 1),
        "gpu_total_mb": round(gpu_total, 1),
        "gpu_temp_c": round(gpu_temp, 1),
        "gpu_util_pct": round(gpu_util, 1),
        "created_at": _now().isoformat(),
    }
    try:
        repo.insert_resource_sample(sample)
        _sample_counter += 1
        if _sample_counter % 20 == 0:
            cutoff = (_now() - timedelta(days=RETENTION_DAYS)).isoformat()
            repo.prune_resource_samples(cutoff)
    except Exception:
        logger.exception("Salvataggio campione risorse fallito")
    return sample


def _loop(interval_s: float) -> None:
    # Primo campione senza attesa, poi cadenza regolare.
    sample_once(cpu_interval=None)
    while not _stop_event.wait(interval_s):
        try:
            sample_once(cpu_interval=None)
        except Exception:
            logger.exception("Errore sampler risorse")


def start_sampler(interval_s: float = DEFAULT_INTERVAL_S) -> None:
    global _sampler_thread
    with _sampler_lock:
        if _sampler_thread is not None and _sampler_thread.is_alive():
            return
        _stop_event.clear()
        _sampler_thread = threading.Thread(
            target=_loop, args=(max(5.0, float(interval_s)),),
            name="omnilocal-resource-sampler", daemon=True,
        )
        _sampler_thread.start()
        logger.info("Sampler risorse avviato (ogni %.0fs, retention %d gg)", interval_s, RETENTION_DAYS)


def stop_sampler() -> None:
    _stop_event.set()
