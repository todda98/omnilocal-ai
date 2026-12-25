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
    last_raw = str(agent.get("last_run_at") or "").strip()
    if last_raw.endswith("Z"):
        last_raw = last_raw[:-1] + "+00:00"
    try:
        last = datetime.fromisoformat(last_raw)
    except Exception:
        last = None
    if last is not None:
        if last.tzinfo is not None and today_at.tzinfo is None:
            last = last.astimezone().replace(tzinfo=None)
        elif last.tzinfo is None and today_at.tzinfo is not None:
            last = last.replace(tzinfo=today_at.tzinfo)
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


PANTRY_DIGEST_TITLE = "Dispensa · Avvisi"
PANTRY_DIGEST_KEY = "pantry_digest_date"


def maybe_pantry_digest(log=None, owner_id: str = "default") -> bool:
    """Una volta al giorno scrive un promemoria Dispensa come messaggio nella chat
    'Dispensa · Avvisi' se ci sono scorte basse/esaurite o prodotti in scadenza."""
    import database

    today = datetime.now().date().isoformat()
    if (database.get_settings().get(PANTRY_DIGEST_KEY) or "") == today:
        return False
    try:
        from features.pantry import service as pantry_service
        payload = pantry_service.alerts_payload(owner_id, days=5)
        alerts = payload.get("alerts") or []
        if alerts:
            lines = [f"**Dispensa — promemoria del {today}**"]
            for alert in alerts[:20]:
                lines.append(f"- {alert['message']}")
            if len(alerts) > 20:
                lines.append(f"- … e altri {len(alerts) - 20} avvisi")
            lines.append("")
            lines.append("Apri la Dispensa per aggiornare le scorte o generare la lista della spesa.")
            text = "\n".join(lines)
            conv = None
            for existing in database.list_conversations(owner_id=owner_id):
                if (existing.get("title") or "") == PANTRY_DIGEST_TITLE:
                    conv = existing
                    break
            if conv is None:
                conv = database.create_conversation(title=PANTRY_DIGEST_TITLE, owner_id=owner_id)
            database.add_message(conv["id"], "assistant", text, model="pantry")
            if log:
                log.info("Digest Dispensa scritto (%d avvisi)", len(alerts))
        database.save_settings({PANTRY_DIGEST_KEY: today})
        return True
    except Exception:
        if log:
            log.exception("Digest Dispensa non generato")
        return False


TRAINING_DIGEST_TITLE = "Training personale · Promemoria"


def maybe_training_export(log=None, owner_id: str = "default") -> bool:
    """Controllo periodico della raccolta dati: quando ci sono abbastanza nuovi
    elementi (o è trascorsa la cadenza mensile) esporta il dataset; se
    `auto_train` è attivo avvia anche il training LoRA in background."""
    try:
        from features.training import service as training_service
        due, reason = training_service.is_due(owner_id)
        if not due:
            return False
        result = training_service.build_dataset(owner_id, trigger="schedule")
        if not result.get("examples_count"):
            return False
        if log:
            log.info("Training personale: %s (%s)", result.get("message"), reason)
        settings = training_service.get_settings(owner_id)
        if settings.get("auto_train"):
            try:
                training_service.launch_training(owner_id, trigger="schedule")
            except Exception:
                if log:
                    log.exception("Training personale: avvio automatico non riuscito")
        try:
            import database
            text = (
                f"**Training personale — dataset aggiornato**\n"
                f"- Esempi nel dataset: {result['examples_count']}\n"
                f"- Dati nuovi: {reason}\n"
                f"- File: `{result['dataset_path']}`\n\n"
                + (
                    "Il training è partito in background (auto_train attivo)."
                    if settings.get("auto_train") else
                    "Apri Programmi → Training personale per avviare il training o aggiungere esempi curati."
                )
            )
            conv = None
            for existing in database.list_conversations(owner_id=owner_id):
                if (existing.get("title") or "") == TRAINING_DIGEST_TITLE:
                    conv = existing
                    break
            if conv is None:
                conv = database.create_conversation(title=TRAINING_DIGEST_TITLE, owner_id=owner_id)
            database.add_message(conv["id"], "assistant", text, model="training")
        except Exception:
            if log:
                log.exception("Training personale: promemoria chat non scritto")
        return True
    except Exception:
        if log:
            log.exception("Training personale: controllo raccolta dati fallito")
        return False


HEALTH_BRIEFING_TITLE = "🩺 Briefing Mattutino Salute"
HEALTH_BRIEFING_KEY = "health_briefing_date"


def maybe_health_morning_briefing(log=None, owner_id: str = "default") -> bool:
    """Dopo le 08:00 scrive una volta al giorno il briefing Recupero/Sonno/Allenamento."""
    import database
    import health_connector

    now = datetime.now()
    if now.hour < 8:
        return False
    today = now.date().isoformat()
    if (database.get_settings().get(HEALTH_BRIEFING_KEY) or "") == today:
        return False
    try:
        dash = health_connector.get_health_dashboard(owner_id=owner_id, days=14)
        if int((dash.get("summary") or {}).get("total_records") or 0) == 0:
            return False
        ins = dash.get("insights") or {}
        rec = ins.get("recovery") or {}
        stress = ins.get("stress") or {}
        bed = ins.get("bedtime") or {}
        sleeps = dash.get("sleep_sessions") or []
        last_sl = sleeps[0] if sleeps else None

        lines = [f"**Briefing Mattutino Salute — {today}**"]
        if last_sl:
            tot = int(round(float(last_sl.get("total_min") or 0)))
            lines.append(
                f"- **Sonno:** {tot // 60}h {tot % 60:02d}m"
                + (f" (efficienza {last_sl['efficiency_pct']}%)" if last_sl.get("efficiency_pct") is not None else "")
            )
        lines.append(f"- **Recupero:** {rec.get('score', '—')}% ({rec.get('label', '')})")
        lines.append(f"- **Stress stimato:** {stress.get('score', '—')}/100 ({stress.get('level', '')})")
        lines.append(f"- **Stasera a letto entro le:** {bed.get('target_bedtime', '—')}")
        for tip in (ins.get("daily_advice") or []):
            lines.append(f"- {tip}")

        conv = next(
            (c for c in database.list_conversations(owner_id=owner_id) if (c.get("title") or "") == HEALTH_BRIEFING_TITLE),
            None,
        )
        if conv is None:
            conv = database.create_conversation(title=HEALTH_BRIEFING_TITLE, owner_id=owner_id, persona="salute")
        database.add_message(conv["id"], "assistant", "\n".join(lines), model="salute")
        database.save_settings({HEALTH_BRIEFING_KEY: today})
        if log:
            log.info("Briefing Mattutino Salute generato per %s", today)
        return True
    except Exception:
        if log:
            log.exception("Briefing Mattutino Salute non generato")
        return False


async def scheduler_loop(interval_s: int = 60) -> None:
    """Loop asincrono: ogni `interval_s` controlla gli agenti scaduti e lancia
    le esecuzioni pianificate (trigger='schedule'). Import ritardato per evitare
    cicli di import tra main/agent_runner."""
    import asyncio
    import logging

    import agent_runner
    import database

    log = logging.getLogger("omnilocal.agents.scheduler")
    try:
        stale = database.fail_stale_agent_runs(max_age_minutes=15)
        if stale:
            log.info("Scheduler: chiusi %d run rimasti appesi da avvii precedenti", stale)
    except Exception:
        pass
    while True:
        try:
            await asyncio.sleep(interval_s)
            now = datetime.now()
            for agent in due_agents(database.list_custom_agents(), now):
                if agent.get("id") in agent_runner._RUNNING:
                    continue
                log.info("Scheduler: avvio agente '%s' (%s)", agent.get("name"), agent.get("id"))
                asyncio.create_task(agent_runner.run_custom_agent(agent["id"], trigger="schedule"))
            maybe_pantry_digest(log)
            maybe_training_export(log)
            maybe_health_morning_briefing(log)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Errore nel loop scheduler agenti")
            try:
                await asyncio.sleep(10)
            except Exception:
                return