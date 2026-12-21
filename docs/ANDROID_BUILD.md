# Build Android (Capacitor)

L'app Android è un wrapper Capacitor del frontend in `frontend/`. La build
debug viene eseguita in CI su ogni modifica a `main`; l'APK **release firmato**
viene prodotto solo per i tag `v*` quando i secret di firma sono configurati.
Non esiste ancora una pubblicazione su Play Store.

## Prerequisiti

- **JDK 17** (Temurin o equivalente) e `JAVA_HOME` configurato.
- **Android SDK** con `compileSdk`/`targetSdk` 36 e le build-tools installate
  (`ANDROID_HOME` o `ANDROID_SDK_ROOT`). Il progetto usa `minSdkVersion 26`
  (Android 8.0+) e `compileSdkVersion 36` da `frontend/android/variables.gradle`.
- **Node 22+** e npm.
- **Gradle wrapper** incluso nel repository: non serve installare Gradle a
  mano, usare `gradlew`/`gradlew.bat`.
- Per l'installazione su dispositivo: `adb` (Android platform-tools) e debug
  USB attivo.

## Build debug locale

Dalla radice del repository (PowerShell o bash):

```bash
cd frontend
npm ci
npx tsc --noEmit
npm run build
npx cap sync android
cd android
./gradlew assembleDebug
```

Su Windows usare `.\gradlew.bat assembleDebug`. L'APK di debug viene creato in:

```text
frontend/android/app/build/outputs/apk/debug/app-debug.apk
```

La build debug non usa il keystore release: è firmata con il keystore di debug
e **non va pubblicata** come release.

## Keystore di release

Il keystore **non va mai committato** nel repository: `.gitignore` ignora
`*.jks`, `*.keystore` e `keystore.properties`. Generarlo una sola volta con
`keytool` (JDK 17):

```bash
keytool -genkeypair -v \
  -keystore omnilocal-release.jks \
  -alias omnilocal \
  -keyalg RSA -keysize 2048 -validity 10000
```

`keytool` chiede la password dello store (e, se richiesta, quella della chiave).
Conservare keystore e password in un password manager: se il keystore viene
perso non si possono firmare aggiornamenti con la stessa identità.

Se il keystore usa una password della chiave diversa da quella dello store,
impostare entrambe le variabili in modo coerente; con PKCS12 (default di
`keytool`) di norma coincidono.

## Secret GitHub

Il job `apk-release` di `.github/workflows/build.yml` legge:

| Secret | Contenuto |
| --- | --- |
| `ANDROID_KEYSTORE_BASE64` | file `.jks` codificato in base64 (senza newline) |
| `ANDROID_KEYSTORE_PASSWORD` | password dello store |
| `ANDROID_KEY_ALIAS` | alias della chiave (es. `omnilocal`) |
| `ANDROID_KEY_PASSWORD` | password della chiave |

Per il base64 (senza newline):

```bash
# Linux / macOS
base64 < omnilocal-release.jks | tr -d '\n' > keystore.b64
```

```powershell
# Windows PowerShell
[Convert]::ToBase64String([IO.File]::ReadAllBytes('C:\secure\omnilocal-release.jks')) |
    Set-Content -Encoding ascii keystore.b64
```

Il workflow decodifica il base64 in `$RUNNER_TEMP/omnilocal-release.jks`,
imposta `ANDROID_KEYSTORE_PATH` per la build e cancella il file al termine del
job. Se uno dei quattro secret manca, il job release fallisce con un errore
esplicito e **non pubblica** un APK debug o non firmato.

## Build release locale

Impostare le variabili d'ambiente (in locale `ANDROID_KEYSTORE_PATH` può
puntare direttamente al file `.jks`; usare un percorso assoluto perché Gradle
lo risolve rispetto a `frontend/android/app`):

```powershell
# PowerShell
$env:ANDROID_KEYSTORE_PATH = 'C:\secure\omnilocal-release.jks'
$env:ANDROID_KEYSTORE_PASSWORD = '...'
$env:ANDROID_KEY_ALIAS = 'omnilocal'
$env:ANDROID_KEY_PASSWORD = '...'
cd frontend
npm ci
npm run build
npx cap sync android
cd android
.\gradlew.bat assembleRelease
```

```bash
# bash
export ANDROID_KEYSTORE_PATH="$PWD/../secure/omnilocal-release.jks"
export ANDROID_KEYSTORE_PASSWORD='...'
export ANDROID_KEY_ALIAS='omnilocal'
export ANDROID_KEY_PASSWORD='...'
cd frontend
npm ci
npm run build
npx cap sync android
cd android
./gradlew assembleRelease
```

Se una delle variabili manca o il file non esiste, `build.gradle` interrompe
la build con un errore (`Release signing non configurato` /
`ANDROID_KEYSTORE_PATH non trovato`) invece di produrre un APK unsigned.

Output:

```text
frontend/android/app/build/outputs/apk/release/app-release.apk
```

`minifyEnabled` è ancora `false`: R8/ProGuard non sono attivi finché non
verranno provati su una release completa. Non abilitarli senza una verifica
funzionale su dispositivo.

## Verifica firma e installazione

```bash
# Linux / macOS
apksigner verify --verbose --print-certs \
  frontend/android/app/build/outputs/apk/release/app-release.apk
```

Su Windows usare `apksigner.bat` dalla build-tools più recente, ad esempio:

```powershell
$sdk = $env:ANDROID_HOME
$tools = Get-ChildItem "$sdk\build-tools" -Directory |
    Sort-Object { [version]$_.Name } -Descending |
    Select-Object -First 1
& (Join-Path $tools.FullName 'apksigner.bat') verify --verbose --print-certs `
    .\frontend\android\app\build\outputs\apk\release\app-release.apk
```

Installazione via `adb`:

```bash
adb install -r frontend/android/app/build/outputs/apk/release/app-release.apk
```

Se sul dispositivo è già installata la versione debug, la firma è diversa e
l'aggiornamento fallisce: disinstallare prima la vecchia app
(`adb uninstall ai.omnilocal.phone`), perdendo eventuali dati locali non
esportati.

In CI il job `apk-release` esegue `apksigner verify --print-certs`, genera
`SHA256SUMS` accanto all'APK e carica come artifact `app-release-apk` sia
`app-release.apk` sia `SHA256SUMS`. In locale si può verificare l'hash con
`sha256sum` oppure `Get-FileHash -Algorithm SHA256`.

## Versioni e release

- `frontend/android/app/build.gradle` contiene `versionCode 20` e
  `versionName "2.8.6"`, allineati a `PRODUCT_VERSION` in `backend/version.py`.
- Il `versionCode` deve essere incrementato a ogni release e non può mai
  diminuire; `versionName` va allineato alla versione di prodotto secondo
  [`VERSIONING.md`](VERSIONING.md).
- Il workflow non modifica `versionCode`/`versionName`: un tag `v*` pubblica
  ciò che è nel repository. Il job release verifica il tag con
  `python3 scripts/check_versions.py --tag "$GITHUB_REF_NAME"` e fallisce se
  `versionName`/versione prodotto non corrispondono.
- Il job `apk` (debug) gira su push `main`, pull request e dispatch; è escluso
  sui tag. Il job `apk-release` gira solo su tag `v*`, richiede i secret e
  carica solo APK release firmato e `SHA256SUMS`.

Stato di verifica: in locale `assembleRelease` con un keystore temporaneo e
`apksigner verify --print-certs` sono stati verificati su Windows; la build
release in CI con i secret reali e l'upload dell'artifact su un tag vanno
verificati (`DA VERIFICARE NEL REPO`). La build debug è quella già eseguita
in CI.

## Problemi comuni

- **`Release signing non configurato` / secret mancanti**: configurare i
  quattro secret GitHub; il job release non ripiega su debug.
- **`ANDROID_KEYSTORE_PATH non trovato`**: il file decodificato o il percorso
  locale non esiste; verificare il base64 e usare un percorso assoluto.
- **`Failed to read key ... from store`**: password dello store, alias o
  password della chiave errati; rigenerare i secret.
- **`SDK location not found`**: impostare `ANDROID_HOME`/`ANDROID_SDK_ROOT`
  oppure creare `frontend/android/local.properties` con `sdk.dir=...` (file
  ignorato da Git).
- **`apksigner` non trovato**: installare le Android build-tools nel SDK
  manager e verificare che `ANDROID_HOME` punti alla directory corretta.
- **La UI non cambia nell'APK**: dopo `npm run build` eseguire
  `npx cap sync android`; il build Gradle da solo non ricopia il web.
- **`INSTALL_FAILED_UPDATE_INCOMPATIBLE`**: APK debug e release hanno firme
  diverse; disinstallare la versione precedente prima di installare la nuova.
