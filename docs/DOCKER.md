# Docker e Docker Compose

Il container confeziona **backend API, SPA frontend e** (con profilo `full`)
**l'app Expense Tracker**. I worker pesanti (llama-server, Diffusers, Strata) e
il controllo PC restano sull'host: raggiungili via
`http://host.docker.internal:8080/v1` (Windows/macOS) o networking dell'host
(Linux). Il container non include pesi dei modelli né GPU/CUDA.

## Avvio con Compose

Il token API è **obbligatorio**: il processo ascolta su `0.0.0.0` dentro il
container e `run_server.py` rifiuta l'avvio senza token. Crea un file `.env`
nella root del repository:

```bash
# Linux/macOS
echo "OMNILOCAL_API_TOKEN=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" > .env
docker compose up -d --build
```

```powershell
# Windows PowerShell (token esadecimale, file ASCII senza BOM)
$token = [guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N")
"OMNILOCAL_API_TOKEN=$token" | Set-Content -Encoding ascii .env
docker compose up -d --build
```

Senza `.env` il comando fallisce con
`Imposta OMNILOCAL_API_TOKEN nel .env`; anche `docker compose config` richiede
la variabile. Se vuoi usare un token già esistente in `/data/config.json`,
ricorda che `OMNILOCAL_API_TOKEN` ha precedenza sulla configurazione salvata:
non impostarlo con un valore diverso da quello atteso.

Il servizio pubblica la porta `8000` **solo su `127.0.0.1`** per default e
monta due volumi:

- `omnilocal-data` → `/data` (`OMNILOCAL_DATA_DIR`): `config.json`,
  `app_data.db`, `media/`;
- `omnilocal-models` → `/models` (`MODELS_DIR`): modelli scaricati.

Apri <http://localhost:8000>. Controlla stato, salute e log con:

```bash
docker compose ps
docker compose logs -f omnilocal
docker inspect --format '{{.State.Health.Status}}' omnilocal-ai
curl -fsS http://127.0.0.1:8000/api/status
```

L'immagine esegue il processo come utente non-root (UID/GID `1000` per
default). Verifica con `docker compose exec omnilocal id`. I volumi nominati
ereditano l'ownership dalle directory dell'immagine; se usi bind mount o cambi
UID/GID, allinea i permessi sull'host:

```bash
# Esempio con bind mount ./data e ./models
sudo chown -R 1000:1000 ./data ./models
# Oppure imposta OMNILOCAL_UID/OMNILOCAL_GID nel .env e ricompila
```

## Backup e ripristino dei volumi

Ferma il servizio prima del backup:

```bash
docker compose stop omnilocal
# Backup del volume dati (config.json, app_data.db, media/)
docker run --rm -v omnilocal-ai_omnilocal-data:/data -v "$PWD:/backup" alpine \
  tar czf /backup/omnilocal-data.tar.gz -C /data .
# Ripristino: svuota prima /data se necessario
docker run --rm -v omnilocal-ai_omnilocal-data:/data -v "$PWD:/backup" alpine \
  sh -c 'rm -rf /data/* && tar xzf /backup/omnilocal-data.tar.gz -C /data'
docker compose start omnilocal
```

Il nome del volume dipende dal nome del progetto Compose (`omnilocal-ai_...`);
verificalo con `docker volume ls`. Per i modelli (`/models`) il backup è
opzionale: sono file scaricabili di nuovo. Conserva anche `.env` (token) in un
luogo sicuro e non condividerlo.

## Profili di build, UID/GID e GPU

- `full` (default in `docker-compose.yml`): include frontend e build di
  `programs/expense-tracker`.
- `slim`: salta i bundle opzionali in `programs/`:

```bash
docker build --build-arg OMNILOCAL_PROFILE=slim -t omnilocal-ai:slim .
```

- `OMNILOCAL_UID` e `OMNILOCAL_GID` (default `1000`): UID/GID del processo e
  ownership di `/app`, `/data`, `/models`, `/home/omnilocal`. Si passano come
  build arg (già esposti in `docker-compose.yml` tramite `.env`).
- **GPU**: non è configurata nell'immagine (niente CUDA/torch GPU). I worker
  GPU restano sull'host; non usare `--gpus all` aspettandoti accelerazione da
  questa immagine. Se in futuro servisse, richiede una base CUDA e driver
  compatibili sul host.

## LAN, Tailscale, TLS e reverse proxy

- Default: `OMNILOCAL_BIND=127.0.0.1` in Compose, raggiungibile solo dal host.
- Per LAN/Tailscale, imposta `OMNILOCAL_BIND=0.0.0.0` nel `.env` e apri la
  porta solo sulla rete privata con firewall. Il token resta obbligatorio; usa
  HTTPS (reverse proxy o Tailscale) perché HTTP in chiaro non protegge il token
  sulla rete.
- Il container parla HTTP sulla porta 8000. Per TLS metti davanti un reverse
  proxy (Caddy/Nginx/Traefik) o Tailscale Serve/Funnel con terminazione TLS e
  inoltro a `http://127.0.0.1:8000`; non esporre `8000:8000` su Internet.
- `OMNILOCAL_INSECURE_LAN=1` bypassa il controllo del token: usalo solo su reti
  fidate e mai su Internet. Con Compose non è impostato di default.
- Se usi un reverse proxy, conserva l'header `Authorization` o
  `X-OmniLocal-Token` e aggiorna l'healthcheck se cambi porta.

## Variabili e sicurezza

- `OMNILOCAL_API_TOKEN`: obbligatorio in Compose; il token e gli altri dati in
  `/data/config.json` sono persistenti. Proteggi il volume e non condividerlo.
- `OMNILOCAL_DATA_DIR=/data`, `MODELS_DIR=/models`.
- Il token in `/data/config.json` può essere generato al primo avvio, ma con
  `OMNILOCAL_API_TOKEN` impostato vale la variabile d'ambiente.
- Il container non include segreti dei modelli né pesi: scaricali o montali
  nel volume `/models`.
- Il container ha accesso alla rete per download/aggiornamenti e non applica
  `local_only` alle chiamate in uscita del container stesso; `local_only` è un
  lock applicativo del backend, non un firewall di rete.

## Limiti noti

- GPU, voice engine nativo, PC Agent, desktop Windows e worker ML non sono nel
  container.
- La healthcheck usa `GET /api/status`; se cambi porta o aggiungi un reverse
  proxy, aggiorna di conseguenza.
- Sul filesystem Docker i permessi del volume devono consentire al processo del
  container (UID/GID configurato) di creare `app_data.db` e `media/`.
- L'immagine non viene pubblicata automaticamente su un registry dal workflow
  di release; costruiscila localmente o con la tua pipeline.

Vedi anche [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md),
[`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md) e
[`FAILURE_MODES.md`](FAILURE_MODES.md).
