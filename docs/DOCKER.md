# Docker e Docker Compose

Il container confeziona **backend API, SPA frontend e** (con profilo `full`)
**l'app Expense Tracker**. I worker pesanti (llama-server, Diffusers, Strata) e
il controllo PC restano sull'host: raggiungili via
`http://host.docker.internal:8080/v1` (Windows/macOS) o networking dell'host
(Linux).

## Avvio con Compose

```bash
git clone https://github.com/todda98/omnilocal-ai.git
cd omnilocal-ai
docker compose up -d --build
```

Il servizio pubblica la porta `8000` e monta due volumi:

- `omnilocal-data` → `/data` (`OMNILOCAL_DATA_DIR`): `config.json`,
  `app_data.db`, `media/`;
- `omnilocal-models` → `/models` (`MODELS_DIR`): modelli scaricati.

Apri <http://localhost:8000>. Controlla stato e log con:

```bash
docker compose ps
docker compose logs -f omnilocal
```

## Profili di build

- `full` (default in `docker-compose.yml`): include frontend e build di
  `programs/expense-tracker`.
- `slim`: salta i bundle opzionali in `programs/`:

```bash
docker build --build-arg OMNILOCAL_PROFILE=slim -t omnilocal-ai:slim .
```

## Variabili e sicurezza

- `OMNILOCAL_API_TOKEN`: il container ascolta su `0.0.0.0` e rifiuta l'avvio se
  non trova un token (`OMNILOCAL_API_TOKEN`, oppure `api_token` in un
  `config.json` già presente nel volume `/data`). Impostalo nel compose o in un
  file `.env` prima di avviare; non usare l'override senza token su reti non
  fidate.
- `OMNILOCAL_DATA_DIR=/data`, `MODELS_DIR=/models`.
- `OMNILOCAL_INSECURE_LAN=1` bypassa il controllo del token: usalo solo su reti
  fidate e mai su Internet.
- Il token e gli altri dati in `/data/config.json` sono persistenti: proteggi il
  volume e non condividerlo.
- Il container non include i segreti dei modelli né pesi: scaricali o montali
  nel volume `/models`.

## Limiti noti

- GPU, voice engine nativo, PC Agent, desktop Windows e worker ML non sono nel
  container.
- `local_only` blocca le funzioni di rete del backend, ma non impedisce al
  container di avere accesso alla rete per download/aggiornamenti.
- La healthcheck usa `GET /api/status`; se cambi porta o aggiungi un reverse
  proxy, aggiorna di conseguenza.
- Sul filesystem Docker i permessi del volume devono consentire al processo del
  container di creare `app_data.db` e `media/`.

Vedi anche [`INSTALL_WINDOWS.md`](INSTALL_WINDOWS.md) e
[`PRIVACY_ENFORCEMENT.md`](PRIVACY_ENFORCEMENT.md).
