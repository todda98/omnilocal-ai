# Roadmap

Stato sintetico delle priorità. Non ci sono date promesse: il progetto è
mantenuto in modo best-effort. Le voci completate restano qui solo come
contesto.

## Sicurezza e privacy

- [x] Privacy Lock `local_only` applicato a LLM, ricerca web, meteo, MCP, tool
  PC, CLI, `/loop` e TTS con fallback cloud; dettagli e lacune in
  [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- [x] Policy di segnalazione vulnerabilità e modello di sicurezza.
- [ ] Copertura `local_only` per download/aggiornamenti, gateway
  OpenAI-compatible, estrazione memorie e chiamanti TTS frontend.
- [ ] Protezione/deduplicazione delle API distruttive e test di regressione
  aggiuntivi su App Factory e worker.
- [ ] Verifica di firma degli artefatti di release e hardening ulteriore del
  packaging.

## Qualità e documentazione

- [x] README breve con stato funzionalità, limiti noti e link alla
  documentazione.
- [x] Documenti separati per funzionalità, architettura, privacy, sicurezza,
  MCP, App Factory, testing e licenza.
- [ ] Documentare in modo completo API, migrazioni dati, lifecycle e modalità di
  guasto.
- [ ] Aumentare la copertura dei test sulle funzioni sperimentali e sui
  percorsi frontend.
- [ ] Rimuovere gradualmente i caratteri non UTF-8 residui nei documenti e nei
  commenti storici.

## Prodotto

- [ ] Release Windows e Android più riproducibili e verificate.
- [ ] Migliore esperienza di primo avvio per modelli locali e motori vocali.
- [ ] App Factory con consenso per-app e isolamento più forte delle app
  generate.
- [ ] Completare e stabilizzare Live Voice, web worker/WebGPU e PC control.

Le funzioni presenti e il loro stato sono elencati in
[`FEATURES.md`](FEATURES.md).
