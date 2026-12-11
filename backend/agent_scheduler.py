"""Fase 6: logica pura di schedulazione degli agenti personalizzati.

Nessuna dipendenza da DB/FastAPI: cosi' la funziona "giornaliero/settimanale"
e' testabile in isolamento (backend/tests/test_phase6.py).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

VALID_SCHEDULES = ("off", "daily", "weekly")
WEEKDAY_LABELS_IT = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]


def parse_hhmm(value: str) -> Optional[timedelta]:
    """'08:30' -> timedelta(hours=8, minutes=30); None se non valido."""
    try:
        h, m = str(value or "").strip().split(":")
        h, m = int(h), int(m)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return timedelta(hours=h, minutes=m)
    except Exception:
        pass
    return None


def compute_next_run(agent: Dict[str, Any], now: datetime) -> Optional[datetime]:
    """Prossima esecuzione prevista (UTC locale del server) per schedule active."""
    sched = (agent.get("schedule") or "off").strip().lower()
    if sched not in ("daily", "weekly"):
        return None
    if not int(agent.get("enabled", 1)):
        return None
    tod = parse_hhmm(agent.get("schedule_time") or "08:00") or timedelta(hours=8)
    today_at = now.replace(hour=0, minute=0, second=0, microsecond=0) + tod
    if sched == "daily":
        return today_at if now < today_at else today_at + timedelta(days=1)
    # weekly: schedule_day 0=lun ... 6=dom (python weekday())
    target_dow = int(agent.get("schedule_day", 0)) % 7
    days_ahead = (target_dow - now.weekday()) % 7
    candidate = today_at + timedelta(days=days_ahead)
    if candidate <= now:
        candidate += timedelta(days=7)
    return candidate


def is_due(agent: Dict[str, Any], now: datetime) -> bool:
    """True se l'agente va eseguito ORA (non ancora eseguito per la finestra corrente)."""
    sched = (agent.get("schedule") or "off").strip().lower()
    if sched not in ("daily", "weekly") or not int(agent.get("enabled", 1)):
        return False
    tod = parse_hhmm(agent.get("schedule_time") or "08:00") or timedelta(hours=8)
    today_at = now.replace(hour=0, minute=0, second=0, microsecond=0) + tod
    if now < today_at:
        return False
    if sched == "weekly":
        target_dow = int(agent.get("schedule_day", 0)) % 7
        if now.weekday() != target_dow:
            return False
    last_raw = agent.get("last_run_at") or ""
    try:
        last = datetime.fromisoformat(last_raw)
    except Exception:
        last = None
    if last and last >= today_at:
        # già eseguito per questa finestra
        if sched == "daily":
            return False
        # weekly: controlla che non sia dello stesso giorno target
        if last.weekday() == int(agent.get("schedule_day", 0)) % 7:
            return False
    return True


def due_agents(agents: List[Dict[str, Any]], now: datetime) -> List[Dict[str, Any]]:
    return [a for a in agents if is_due(a, now)]


async def scheduler_loop(interval_s: int = 60) -> None:
    """Loop asincrono: ogni `interval_s` controlla gli agenti scaduti e lancia
    le esecuzioni pianificate (trigger='schedule'). Import ritardato per evitare
    cicli di import tra main/agent_runner."""
    import asyncio
    import logging

    import agent_runner
    import database

    log = logging.getLogger("omnilocal.agents.scheduler")
    while True:
        try:
            await asyncio.sleep(interval_s)
            now = datetime.now()
            for agent in due_agents(database.list_custom_agents(), now):
                log.info("Scheduler: avvio agente '%s' (%s)", agent.get("name"), agent.get("id"))
                asyncio.create_task(agent_runner.run_custom_agent(agent["id"], trigger="schedule"))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Errore nel loop scheduler agenti")
            try:
                await asyncio.sleep(10)
            except Exception:
                return