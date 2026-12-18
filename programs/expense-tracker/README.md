# 💸 Spese — Expense Tracker

App web per il tracking delle spese personali con un'interfaccia fintech
premium (dark-first). Importa gli estratti conto (Revolut e altre banche),
categorizza automaticamente le transazioni, visualizza grafici e report, e
gestisci budget mensili con avvisi al superamento.

**Local-first con sync opzionale:** senza account tutti i dati restano solo nel
tuo browser (`localStorage`). Con un account (email/password, magic link o
Google) i dati si sincronizzano in cloud su Supabase, con **Row Level Security**
che isola i dati di ogni utente.

## Funzionalità

- 📥 **Import estratti conto**
  - **Revolut**: i CSV vengono riconosciuti automaticamente.
  - **Altre banche**: importer CSV generico con mappatura colonne guidata
    (data, descrizione, importo singolo con segno oppure colonne
    Dare/Avere separate). Gestisce formati numerici sia europei (`1.234,56`)
    che anglosassoni (`1,234.56`).
  - **Manuale**: form per aggiungere singoli movimenti.
  - Deduplicazione automatica dei movimenti già importati.
- 🏷️ **Categorizzazione automatica** basata su regole a parole chiave, con
  override manuale (le categorie impostate a mano non vengono sovrascritte).
- 📊 **Dashboard** con riepilogo entrate/uscite/saldo, grafico a ciambella
  delle spese per categoria, andamento mensile e dettaglio percentuale.
- 🎯 **Budget mensili** per categoria, con barre di avanzamento e avvisi
  quando ti avvicini o superi il limite.
- ⚙️ **Impostazioni**: gestione categorie e regole, export di un backup JSON,
  reset dei dati.
- 🔐 **Account e sync cloud** (opzionale): login con email/password, magic link
  o Google; sincronizzazione local-first tra dispositivi; tema chiaro/scuro.

## Roadmap

- **Fase 1 — ✅ Fatto**: app completa (import CSV Revolut/altre banche + manuale,
  categorizzazione, dashboard, budget), account e sync cloud, UI premium.
- **Fase 2 — Online + monetizzazione**: deploy web (vedi [`DEPLOY.md`](./DEPLOY.md)),
  pubblicazione su Google Play (PWA + Capacitor), abbonamento €2/mese via Stripe.
- **Fase 3 — Funzioni premium**:
  - 💎 **Collegamento automatico della banca** (Open Banking / PSD2) per
    sincronizzare i movimenti senza caricare CSV. Copre Revolut e ~2.000+ banche
    europee tramite un aggregatore (es. GoCardless Bank Account Data, piano free
    per iniziare). Nota: Google Pay non è un conto e non è collegabile
    direttamente — le sue spese passano dalla carta/banca sottostante, che si
    collega via Open Banking. Richiede backend (Supabase Edge Functions) e
    riconsenso ogni ~90 giorni per legge PSD2.
  - Import Excel `.xlsx`, multi-valuta con conversione, app iOS.

## Stack tecnico

- [React](https://react.dev/) + [TypeScript](https://www.typescriptlang.org/)
- [Vite](https://vite.dev/) (build tool)
- [Tailwind CSS](https://tailwindcss.com/) v4 (styling)
- [Recharts](https://recharts.org/) (grafici)
- [PapaParse](https://www.papaparse.com/) (parsing CSV)
- [Zustand](https://github.com/pmndrs/zustand) con persistenza su `localStorage`
- [Supabase](https://supabase.com/) (auth + database Postgres) per login e sync
- [Inter](https://rsms.me/inter/) (font, incluso nel bundle)

## Come avviare

```bash
npm install      # installa le dipendenze
npm run dev      # avvia il server di sviluppo (http://localhost:5173)
npm run build    # build di produzione in dist/
npm run preview  # anteprima della build di produzione
```

## Provalo subito

In `examples/revolut-sample.csv` trovi un estratto conto Revolut di esempio:
avvia l'app, vai su **Importa** e carica quel file per vedere subito dashboard,
categorizzazione e report popolati con dati realistici.

## Struttura del progetto

```
src/
  types.ts              Tipi del dominio (Transaction, Category, Budget, ...)
  store.ts              Stato globale (Zustand) con persistenza
  lib/
    categories.ts       Categorie predefinite + regole a parole chiave
    categorize.ts       Logica di categorizzazione automatica
    csv.ts              Parsing CSV, riconoscimento Revolut, mapping generico
    parseAmount.ts      Parsing robusto di importi e date multi-formato
    analytics.ts        Aggregazioni per dashboard e budget
    format.ts           Formattazione valuta/date (locale it-IT)
  components/
    Dashboard.tsx       Riepilogo + grafici
    Transactions.tsx    Tabella movimenti con filtri e modifica categoria
    ImportView.tsx      Import CSV (Revolut/generico) + mappatura colonne
    ManualEntry.tsx     Inserimento manuale movimenti
    Budgets.tsx         Budget mensili con avvisi
    Settings.tsx        Gestione categorie + export/reset dati
    ui.tsx              Componenti UI riutilizzabili
```
