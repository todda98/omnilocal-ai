# Roadmap

Priorità pubbliche del progetto, ordinate in `Now`, `Next` e `Later`. Non ci
sono date promesse: il progetto è mantenuto in modo best-effort e le voci
possono spostarsi o chiudersi in base a contributi, hardware disponibile e
credenziali di release. Lo stato qui riportato è allineato alla tabella di
[`FEATURES.md`](FEATURES.md); se cambia lo stato di una funzione, vanno
aggiornati entrambi i documenti.

Legenda dello stato: **Aperto**, **In corso**, **Parziale** (esiste una base o
una mitigazione, manca la chiusura), **Bloccato da credenziale** (serve un
certificato, un segreto o un accesso esterno; il codice può essere pronto ma
la firma reale va verificata nel repository). Quando un dato non è verificabile
in locale viene marcato `DA VERIFICARE NEL REPO`.

## Now

### 1. App Factory: origine separata e isolamento delle micro-app

- **Problema:** le app generate e quelle interne girano same-origin rispetto
  alla UI: la CSP, il consenso locale e la validazione di ID/stato riducono il
  rischio, ma il codice fidato può ancora raggiungere l'API e `window.OmniApp`
  senza una vera separazione di origine.
- **Stato:** Aperto. In `FEATURES.md` App Factory è **Beta**; consenso, CSP e
  test di autorizzazione/state sono presenti, l'origine separata non ancora.
  Vedi [`APP_FACTORY_SECURITY.md`](APP_FACTORY_SECURITY.md).
- **Criterio di uscita:** le app interne girano su un'origine distinta (o con
  isolamento equivalente) mantenendo il contratto `window.OmniApp` e le API
  necessarie; CSP e consenso restano attivi; test automatici dimostrano che
  un'app non può accedere ai dati della UI; documentazione e matrice di fiducia
  aggiornate.
- **Issue:** — (nessuna Issue pubblica tracciata; aprirla se si vuole
  raccogliere requisiti della community).

### 2. Firma degli artefatti di release (APK Android e desktop Windows)

- **Problema:** l'APK debug non è una release stabile e gli artefatti firmati
  richiedono keystore/certificato esterni al repository. Senza una verifica
  ripetibile, release e checksum possono non corrispondere.
- **Stato:** Parziale / Bloccato da credenziale. I workflow di firma e verifica
  (`apksigner`, `SHA256SUMS`, WebView2) sono presenti; keystore Android,
  certificato desktop e relativa esecuzione reale sono `DA VERIFICARE NEL REPO`.
  In `FEATURES.md` Android è **Sperimentale** e Desktop Windows è **Beta**.
- **Criterio di uscita:** una release firmata con chiave di release Android
  supera `apksigner verify` senza errori; il desktop è firmato quando il
  certificato è disponibile; gli asset pubblicati coincidono con i checksum; in
  assenza di certificato la release è dichiarata esplicitamente non firmata e
  nessun APK debug viene pubblicato come stabile. Guide
  [`ANDROID_BUILD.md`](ANDROID_BUILD.md), [`DESKTOP.md`](DESKTOP.md) e
  [`RELEASING.md`](RELEASING.md) aggiornate.
- **Issue:** — (aprire una Issue se il certificato non è disponibile e si vuole
  tracciare lo stato pubblicamente).

### 3. Updater desktop e policy di aggiornamento

- **Problema:** l'aggiornamento del desktop deve essere verificabile e non può
  sovrascrivere dati locali, configurazione o fiducia dell'utente. Policy e
  comportamento reale dell'updater non sono coperti dalla CI di questo
  repository.
- **Stato:** Aperto / `DA VERIFICARE NEL REPO`. In `FEATURES.md` il desktop è
  **Beta**; la build e il controllo WebView2 sono documentati, l'updater
  completo e la verifica della fonte non sono ancora un criterio automatizzato.
- **Criterio di uscita:** policy di aggiornamento documentata (manuale o
  automatica, frequenza, opt-out, provenienza); il flusso di aggiornamento
  verifica hash/firma dell'artefatto, non tocca DB/config/login e non invia
  dati del task; esiste un test o smoke test documentato del percorso di
  aggiornamento e rollback. Vedi [`DESKTOP.md`](DESKTOP.md) e
  [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md).
- **Issue:** —.

### 4. Copertura `local_only` per i canali residui

- **Problema:** il Privacy Lock copre i canali della chat, ma il gateway
  OpenAI-compatible non applica `local_only`; download, aggiornamenti,
  estrazione memorie e chiamanti TTS del frontend vanno tenuti sotto controllo
  e verificati con test di rete finta.
- **Stato:** Parziale. In `FEATURES.md` il gateway OpenAI-compatible è **Beta**
  con nota "non applica `local_only`"; la matrice completa dei residui è in
  [`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
- **Criterio di uscita:** ogni canale elencato in `PRIVACY_ENFORCEMENT.md` ha un
  gate o un'eccezione documentata; con `local_only` attivo il gateway rifiuta i
  provider esterni, download/aggiornamenti sono dichiarati come eccezioni
  esplicite, estrazione memorie e TTS frontend sono bloccati verso servizi
  esterni; test con fake di rete e documentazione aggiornati.
- **Issue:** —.

## Next

### 5. Migliore esperienza di primo avvio per modelli locali e motori vocali

- **Problema:** un nuovo utente deve capire quale runtime/modello manca, come
  scaricarlo e perché una voce o un'immagine non è disponibile, senza errori
  tecnici o download opachi.
- **Stato:** Aperto. In `FEATURES.md` provider locali, voce e media sono
  **Beta**; il download dei pesi dipende dal hardware e dalla rete.
- **Criterio di uscita:** onboarding guidato per modello testuale, voce e
  immagine con rilevamento di runtime, spazio disco, GPU/CPU e requisiti;
  errori azionabili con link a configurazione e log; percorso verificato su
  Windows pulito e ambiente senza WebView2/GPU secondo
  [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md).
- **Issue:** —.

### 6. Test end-to-end, di sicurezza e copertura delle funzioni sperimentali

- **Problema:** i percorsi frontend, Live Voice, WebGPU, PC control e alcuni
  flussi distruttivi sono coperti solo in parte da test automatici; le API
  distruttive possono essere richiamate in modo duplicato.
- **Stato:** Parziale. Marker `security`/`e2e` e test di sicurezza esistono;
  molti motori reali e dispositivi non sono eseguiti in CI.
- **Criterio di uscita:** uno smoke E2E API/frontend stabile e documentato in
  [`TESTING.md`](TESTING.md); test di autorizzazione App Factory/worker e di
  protezione/deduplicazione delle API distruttive; per le funzioni
  **Sperimentale** di `FEATURES.md`, matrice di supporto e limiti espliciti con
  smoke test manuali registrati. Nessun test verde ottenuto con `skip`/`xfail`
  non motivati.
- **Issue:** —.

### 7. Stabilizzare Live Voice, WebGPU e PC control

- **Problema:** Live Voice/Qwen-Omni, WebGPU on-device e controllo PC sono
  sperimentali, dipendono da hardware/browser e richiedono approvazioni di
  sicurezza; un errore del worker o del dispositivo può bloccare il turno.
- **Stato:** Aperto. In `FEATURES.md` sono **Sperimentale** con copertura
  parziale.
- **Criterio di uscita:** comportamenti e limiti documentati per browser/GPU
  supportati; test di loop/guardia e sicurezza restano verdi; il worker reale
  non viene eseguito in CI ma esiste una procedura di smoke test su dispositivo
  reale con esito registrato; eventuali promozioni a **Beta** in
  `FEATURES.md` solo dopo tale verifica.
- **Issue:** —.

### 8. Release Windows/Android più riproducibili e verificate

- **Problema:** build locali, installer, Docker e release possono divergere per
  dipendenze, lockfile, action o runtime; una release deve dimostrare di
  poter essere riprodotta e installata da zero.
- **Stato:** Parziale. Lockfile con hash, workflow di release e Docker sono
  presenti; dry-run e smoke su Windows pulito, VM senza WebView2 e dispositivo
  reale sono `DA VERIFICARE NEL REPO`.
- **Criterio di uscita:** release dry-run verde con asset, `SHA256SUMS` e
  checksum coerenti; `install.ps1` e `install.sh` verificano hash e
  prerequisiti; Docker parte non-root con token esplicito e risponde healthy;
  checklist di [`RELEASING.md`](RELEASING.md) completata per una release
  candidata.
- **Issue:** —.

## Later

### 9. Inventario licenze di terze parti e compliance AGPL

- **Problema:** la licenza del progetto è AGPL-3.0, ma un inventario
  automatico delle licenze delle dipendenze e degli asset di terze parti non è
  ancora prodotto né controllato in CI.
- **Stato:** Aperto. `LICENSING.md`, `CLA.md` e il riconoscimento GitHub sono
  documentati; l'inventario generato è ancora da fare.
- **Criterio di uscita:** inventario delle dipendenze/asset di terze parti
  generato da sorgente tracciato e verificato in CI (o procedura manuale
  documentata con revisione periodica); eventuali licenze incompatibili
  segnalate in [`LICENSING.md`](LICENSING.md).
- **Issue:** —.

### 10. Pulizia dei caratteri non UTF-8 residui e uniformità documentale

- **Problema:** esistono ancora caratteri non UTF-8 in documenti e commenti
  storici (per esempio in voci vecchie del changelog), con rischio di
  visualizzazione corrotta.
- **Stato:** Parziale. I nuovi file e gli script di controllo versioni
  richiedono UTF-8 rigoroso; la pulizia storica è ancora da completare.
- **Criterio di uscita:** un controllo automatico UTF-8 sui documenti e sul
  codice tracciato non trova byte non validi; i file storici vengono convertiti
  senza perdere informazioni; nessun BOM non voluto nei file di configurazione.
- **Issue:** —.

### 11. Manutenzione continuativa della roadmap e delle matrici

- **Problema:** una roadmap senza manutenzione si scollega dalle funzionalità e
  dai test reali; i criteri di uscita possono diventare obsoleti.
- **Stato:** In corso. Questa pagina è linkata dal README e va allineata a ogni
  release.
- **Criterio di uscita:** alla release, `ROADMAP.md`, `FEATURES.md`,
  `CHANGELOG.md` e `TESTING.md` vengono confrontati; ogni voce ha stato e
  criterio verificabile o viene spostata/chiusa; i riferimenti a
  `DA VERIFICARE NEL REPO` vengono risolti o motivati.
- **Issue:** —.

Le funzioni presenti, il loro stato e i test associati sono in
[`FEATURES.md`](FEATURES.md).
