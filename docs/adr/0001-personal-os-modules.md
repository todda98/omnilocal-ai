# ADR 0001 — Moduli Personal OS (Dispensa, Dashboard, Programmi, Finanze)

- Stato: accettato
- Data: 2026-12-16

## Contesto
OmniLocal AI è una suite locale (FastAPI + React) per chat, media e automazione.
Si vuole aggiungere un livello "Personal OS": gestione casa (dispensa), monitoraggio
attività/risorse, registro di programmi eseguibili e gestione finanziaria personale,
mantenendo tutto sul server dell'utente e senza servizi cloud.

## Decisione
1. **Moduli isolati in `backend/features/<dominio>/`**: ogni dominio espone
   `schemas.py`, `repository.py`, `service.py`, `router.py` ed eventuale `tools.py`.
   Le dipendenze tra domini passano solo da `database` e dalle migrazioni.
2. **Migrazioni SQL versionate** in `backend/migrations/` applicate all'avvio da
   `apply_migrations(conn)` con tabella `schema_migrations`. Niente modifiche manuali
   allo schema; le nuove tabelle sono in `001_personal_os.sql`.
3. **Dispensa con conferma obbligatoria**: le quantità non cambiano mai in modo
   implicito. L'agente propone una bozza (`add`/`consume`/`update`), l'utente la
   conferma (`confirmed=true`), solo allora il servizio scrive. La UI usa una
   conferma esplicita prima di ogni consumo. La digest giornaliera è un avviso,
   non una modifica.
4. **Programmi con allowlist e approvazione**: i comandi CLI richiedono un
   eseguibile in allowlist e, se `requires_approval`, un consenso esplicito a ogni
   esecuzione. Output troncato (`MAX_OUTPUT_CHARS`), timeout limitato 1–300 s,
   argomenti passati come lista (niente shell). I programmi built-in (Finanze,
   Dispensa) sono `internal` e non modificabili/eliminabili.
5. **Dashboard**: il campionatore risorse (`stats_collector`) gira nel processo
   server (solo non-worker) a intervalli di 15 s e conserva uno storico con
   retention; l'attività LLM è aggregata per giorno dai dati già esistenti.
6. **Finanze**: import CSV con rilevamento separatore/colonne e anteprima; nessuna
   dipendenza da librerie Excel nel MVP. Le ricorrenti registrano un movimento
   quando richiesto ("Registra ora") e spostano `next_date` di un mese.
7. **Tool agente**: i tool della dispensa sono registrati nel catalogo
   (`pc_agent_catalog.py`) e nella allowlist sicura (`agent_runner.py`) solo per
   lettura e aggiunta alla lista della spesa; le modifiche alle quantità richiedono
   sempre la conferma dell'utente.

## Conseguenze
- I dati restano in SQLite locale, facili da includere nel backup zip esistente.
- I test di integrazione coprono migrazioni, flussi con conferma, tool, statistiche,
  programmi (approvazione/allowlist/timeout) e finanze (budget, ricorrenti,
  portafoglio, import CSV).
- Eventuali estensioni future (Excel, prezzi di mercato, notifiche push) possono
  essere aggiunte come nuovi moduli/migrazioni senza toccare i router esistenti.
