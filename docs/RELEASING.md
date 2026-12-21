# Checklist di release

Questa checklist vale per una release stabile o prerelease. I workflow sono in
`.github/workflows/ci.yml`, `.github/workflows/build.yml` e
`.github/workflows/release.yml`.

## 1. Codice e CI

- [ ] La CI è verde su `main` (test backend, frontend, App Factory, audit).
- [ ] I test manuali richiesti da [`TESTING.md`](TESTING.md) sono stati fatti
      dove applicabile (desktop Windows, Android, voce, generazione immagini).
- [ ] Non ci sono segreti, keystore o file locali nel diff (`git diff --check`).

## 2. Changelog e versioni

- [ ] `CHANGELOG.md` ha le voci della release sotto una sezione
      `## [X.Y.Z] - YYYY-MM-DD` (Keep a Changelog) e una nuova sezione
      `## [Unreleased]`.
- [ ] `backend/version.py` contiene `PRODUCT_VERSION = "X.Y.Z"`.
- [ ] Sono allineati `backend/config.example.json`, `frontend/package.json`,
      `frontend/package-lock.json`, `backend/main.py`, `backend/config.py` e
      `frontend/android/app/build.gradle` (`versionName`; incrementa
      `versionCode`).
- [ ] `python scripts/check_versions.py` passa.
- [ ] Per modifiche a DB/config/API: `docs/MIGRATION.md` è aggiornato e il bump
      SemVer segue [`VERSIONING.md`](VERSIONING.md).

## 3. Tag e build

- [ ] Il tag `vX.Y.Z` corrisponde esattamente a `PRODUCT_VERSION`:
      `python scripts/check_versions.py --tag vX.Y.Z`.
- [ ] Il tag viene creato sul commit di release e pubblicato
      (`git push origin vX.Y.Z`).
- [ ] Il workflow `Release` produce l'eseguibile Windows (con installer, se
      previsto dal workflow) e i pacchetti Linux, con hash e firma verificati.
- [ ] Il workflow `Build` su tag produce l'APK release firmato e
      `SHA256SUMS`; il job debug non viene eseguito sui tag.

## 4. Segreti e firma

- [ ] I secret GitHub per la firma sono configurati e non sono mai committati:
      `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`,
      `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` per Android; i secret del
      certificato Windows per il job desktop.
- [ ] Un tag senza secret di firma fallisce esplicitamente: il flusso non
      pubblica un APK debug o un eseguibile non firmato al posto della release.
- [ ] Dopo la build verifica firma e hash:
      - Android: `apksigner verify --print-certs app-release.apk` e
        `sha256sum -c SHA256SUMS` (oppure `Get-FileHash` su Windows);
      - Windows: firma Authenticode e hash dell'eseguibile;
      - Linux: hash dei pacchetti.
      Comandi Android in [`ANDROID_BUILD.md`](ANDROID_BUILD.md).

## 5. Note di rilascio e pubblicazione

- [ ] Le note di rilascio derivano da `CHANGELOG.md` e indicano migrazioni,
      requisiti o incompatibilità note.
- [ ] Verifica che gli asset pubblicati siano quelli del tag e che gli hash
      coincidano con quelli calcolati in build.
- [ ] Pubblica solo dopo aver verificato installazione e avvio sul sistema
      target.

## 6. Dopo la release

- [ ] Controlla che il job release sia terminato senza errori e che l'eventuale
      keystore temporaneo sia stato rimosso dal runner (`if: always()`).
- [ ] Apri una nuova sezione `## [Unreleased]` se non è già presente.
- [ ] Non riutilizzare né spostare un tag già pubblicato: una correzione richiede
      una nuova versione.

Nota di verificabilità: in questo ambiente il workflow GitHub Actions, Docker e
la firma su runner reali non sono eseguibili localmente; build locale firmata
(Android/desktop) e controlli versione sono stati eseguiti, mentre pubblicazione
degli asset, secret reali e verifica su un runner CI restano
`DA VERIFICARE NEL REPO`.
