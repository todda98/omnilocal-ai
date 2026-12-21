# Android (PWA e Capacitor)

OmniLocal AI può essere usato da Android in due modi. Il server resta quello
della macchina host: il telefono è un client via LAN o Tailscale.

## Opzione A — PWA

1. Avvia il server con HTTPS raggiungibile dal telefono (per esempio Tailscale
   MagicDNS, `--https`).
2. Apri `https://<host-tailscale>:8443` in Chrome Android.
3. Tocca **Installa app** / **Aggiungi alla schermata Home**.

La PWA non richiede toolchain Android. Per WebGPU nel browser serve HTTPS e un
dispositivo compatibile; la funzione è sperimentale.

## Opzione B — APK Capacitor

Prerequisiti: JDK 17+, Android SDK (`ANDROID_HOME`), Node.js 24+.

```powershell
cd frontend
npm ci
npm run build
npx cap sync android
cd android
.\gradlew.bat assembleDebug
```

APK di debug: `frontend/android/app/build/outputs/apk/debug/app-debug.apk`.
Il server può servire l'APK su `GET /api/download-apk` se il file viene copiato
nella posizione prevista dal backend (vedi `README.md`).

## Accoppiamento e sicurezza

- Accoppia il telefono con **Settings → Connessione → QR pairing**; usa un
  token API e una rete privata.
- Non esporre il backend su Internet senza TLS, token e reverse proxy.
- Il traffico LAN senza TLS è in chiaro: usalo solo su reti fidate.
- L'APK di debug non è firmato per la distribuzione e non è un artefatto di
  release verificato.

## Limiti noti

- Feature parity limitata rispetto al desktop: PC control, worker ML e parte
  dell'integrazione con engine locali restano sull'host.
- Nessun test automatico su dispositivo reale: build e comportamento possono
  variare per versione Android/WebView.
- La build release firmata e la distribuzione sugli store non sono automatizzate
  in questo repository.
