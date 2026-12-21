# Third-party notices — inventario licenze

Questo documento riporta l'inventario delle dipendenze del progetto OmniLocal AI
(licenza **AGPL-3.0**, vedi `LICENSE`) e una verifica preliminare di
compatibilità. Le licenze restano quelle dei rispettivi titolari; in caso di
conflitto vale il testo della licenza del singolo pacchetto. Questo documento
non è un parere legale.

L'inventario è stato generato con:

- `pip-licenses` sui pacchetti installati corrispondenti ai lock
  `backend/requirements.lock`, `backend/requirements-audio.lock` e
  `backend/requirements-dev.lock`;
- `license-checker --production` su `frontend/` e `programs/expense-tracker/`;
- metadati PyPI/npm per le dipendenze opzionali desktop e training, non
  installate nell'ambiente di sviluppo usato per l'inventario.

Per le dipendenze transitive fanno fede i file
`backend/requirements*.lock`, `frontend/package-lock.json`,
`programs/expense-tracker/package-lock.json` e i manifest dei profili
opzionali. Le versioni esatte sono quelle dei lock committati.

## Verifica di compatibilità con AGPL-3.0

- **Backend Python (runtime e audio):** tutte le dipendenze sono permissive
  (MIT, BSD, Apache-2.0, ISC/Unlicense, PSF-2.0, MIT-CMU) oppure MPL-2.0
  (`certifi`). MPL-2.0 è una licenza weak copyleft compatibile con AGPL-3.0:
  vanno mantenuti notice, licenza e, per eventuali modifiche ai file MPL,
  l'obbligo di rendere disponibile il sorgente di quei file. Non risultano
  dipendenze GPL/AGPL-only nel runtime.
- **Frontend:** licenze permissive (MIT, ISC, Apache-2.0, BSD, 0BSD, BlueOak,
  Unlicense, MIT AND ISC), più `lightningcss` MPL-2.0 (transitivo del
  toolchain, incluso nell'output `--production`) e il font Inter con licenza
  OFL-1.1. Per MPL-2.0 valgono le stesse note del backend; per il font
  includere il testo OFL e non rivendere il font separatamente. `xlsx` è
  Apache-2.0 (il finding di sicurezza è separato, vedi
  [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md)).
- **Desktop:** `pywebview` è BSD-3-Clause, `pillow` MIT-CMU, `pystray` è
  **LGPL-3.0**. Il bundle PyInstaller include `pystray`: in distribuzione
  vanno rispettati gli obblighi LGPL (notice, licenza, possibilità di
  sostituire la libreria) e va verificata la modalità di impacchettamento.
  `PyInstaller` è GPL-2.0-or-later con la speciale eccezione del bootloader che
  consente di distribuire eseguibili generati con qualunque licenza; è usato
  solo come strumento di build.
- **Training opzionale:** non fa parte del bundle distribuito e va installato
  in un ambiente separato. `unsloth` e la maggior parte delle dipendenze sono
  Apache-2.0; `unsloth_zoo` è **LGPL-3.0-or-later** e `bitsandbytes` è MIT.
- **Altri componenti esterni** (modelli, runtime, CLI) non sono coperti dalla
  licenza del progetto: verificare la licenza di ciascun componente.

## Backend Python — runtime (`backend/requirements.lock`)

| Pacchetto | Versione | Licenza |
| --- | --- | --- |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| fastapi | 0.165.0 | MIT |
| h11 | 0.16.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpcore2 | 2.18.1 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx2 | 2.18.1 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| mcp | 2.3.0 | MIT |
| mcp-types | 2.3.0 | MIT |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| psutil | 7.2.2 | BSD-3-Clause |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| pywin32 | 312 | PSF-2.0 |
| pyyaml | 6.0.4 | MIT |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| safetensors | 0.8.0 | Apache-2.0 |
| sse-starlette | 4.0.0 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| truststore | 0.10.5 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| watchfiles | 1.3.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |
| yt-dlp | 2026.12.12 | Unlicense |

`pywin32` è installato solo su Windows: nel lock ha il marker
`sys_platform == "win32"` ed è richiesto da `mcp`.

## Backend Python — profilo audio (`backend/requirements-audio.lock`)

| Pacchetto | Versione | Licenza |
| --- | --- | --- |
| av | 19.0.2 | BSD-3-Clause |

## Backend Python — sviluppo (`backend/requirements-dev.lock`)

Queste dipendenze servono solo per test, lock e audit e non sono incluse nel
bundle di release. `pip` e `setuptools` sono pinati nel lock (generato con
`--allow-unsafe`) perché `pip-tools` li richiede senza vincolo di versione e
l'installazione usa `--require-hashes`.

| Pacchetto | Versione | Licenza |
| --- | --- | --- |
| boolean.py | 5.0 | BSD-2-Clause |
| build | 1.6.1 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | BSD-3-Clause |
| cyclonedx-python-lib | 11.14.0 | Apache-2.0 |
| defusedxml | 0.7.1 | PSF-2.0 |
| filelock | 4.5.3 | MIT |
| idna | 3.20 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| license-expression | 30.4.4 | Apache-2.0 |
| markdown-it-py | 4.3.0 | MIT |
| mdurl | 0.1.2 | MIT |
| msgpack | 1.2.4 | Apache-2.0 |
| packageurl-python | 0.17.6 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pip | 26.3.1 | MIT |
| pip-api | 0.0.35 | Apache-2.0 |
| pip-audit | 2.10.1 | Apache-2.0 |
| pip-requirements-parser | 32.0.1 | MIT |
| pip-tools | 7.7.0 | BSD-3-Clause |
| platformdirs | 4.16.0 | MIT |
| pluggy | 1.7.0 | MIT |
| py-serializable | 2.2.0 | Apache-2.0 |
| pygments | 2.21.0 | BSD-2-Clause |
| pyparsing | 3.3.4 | MIT |
| pyproject-hooks | 1.3.3 | MIT |
| pytest | 9.2.0 | MIT |
| pytest-cov | 7.1.0 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| rich | 15.0.0 | MIT |
| setuptools | 84.2.1 | MIT |
| sortedcontainers | 2.4.0 | Apache-2.0 |
| tomli | 2.5.0 | MIT |
| tomli-w | 1.2.0 | MIT |
| typing-extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| wheel | 0.48.0 | MIT |

## Frontend (`frontend/package.json`)

Dipendenze dirette di produzione:

| Pacchetto | Licenza |
| --- | --- |
| @capacitor/android | MIT |
| @capacitor/cli | MIT |
| @capacitor/core | MIT |
| @capacitor/local-notifications | MIT |
| @mlc-ai/web-llm | Apache-2.0 |
| @tailwindcss/typography | MIT |
| @tailwindcss/vite | MIT |
| jsqr | Apache-2.0 |
| katex | MIT |
| lucide-react | ISC |
| qrcode | MIT |
| react | MIT |
| react-dom | MIT |
| react-markdown | MIT |
| rehype-katex | MIT |
| remark-gfm | MIT |
| remark-math | MIT |
| tailwindcss | MIT |

Dipendenze di sviluppo:

| Pacchetto | Licenza |
| --- | --- |
| @types/node | MIT |
| @types/qrcode | MIT |
| @types/react | MIT |
| @types/react-dom | MIT |
| @vitejs/plugin-react | MIT |
| oxlint | MIT |
| typescript | Apache-2.0 |
| vite | MIT |

Il controllo `license-checker --production` su `frontend/` copre 288 voci
(287 pacchetti terzi più il pacchetto `frontend` locale `UNLICENSED`): MIT 240,
ISC 21, BlueOak-1.0.0 8, Apache-2.0 8, MPL-2.0 4, BSD-3-Clause 2, Unlicense 2,
0BSD 1, BSD-2-Clause 1. Le uniche voci MPL-2.0 sono `lightningcss` e le sue
varianti di piattaforma.

## Expense Tracker (`programs/expense-tracker/package.json`)

Dipendenze dirette di produzione:

| Pacchetto | Licenza |
| --- | --- |
| @fontsource-variable/inter | OFL-1.1 |
| @supabase/supabase-js | MIT |
| papaparse | MIT |
| react | MIT |
| react-dom | MIT |
| recharts | MIT |
| xlsx | Apache-2.0 |
| zustand | MIT |

Dipendenze di sviluppo:

| Pacchetto | Licenza |
| --- | --- |
| @tailwindcss/vite | MIT |
| @types/papaparse | MIT |
| @types/react | MIT |
| @types/react-dom | MIT |
| @vitejs/plugin-react | MIT |
| tailwindcss | MIT |
| typescript | Apache-2.0 |
| vite | MIT |

Il controllo `license-checker --production` su `programs/expense-tracker/` copre
69 voci (68 pacchetti terzi più il pacchetto locale `UNLICENSED`): MIT 43,
ISC 11, Apache-2.0 9, BSD-3-Clause 2, 0BSD 1, MIT AND ISC 1, OFL-1.1 1.

## Desktop e training (profili opzionali)

| Profilo | Pacchetto | Licenza |
| --- | --- | --- |
| `desktop/requirements-desktop.txt` | pywebview | BSD-3-Clause |
| `desktop/requirements-desktop.txt` | pystray | LGPL-3.0 |
| `desktop/requirements-desktop.txt` | pillow | MIT-CMU |
| `desktop/requirements-desktop.txt` | pyinstaller | GPL-2.0-or-later con eccezione bootloader |
| `tools/personal_training/requirements-train.txt` | unsloth | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | unsloth_zoo | LGPL-3.0-or-later |
| `tools/personal_training/requirements-train.txt` | trl | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | peft | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | datasets | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | transformers | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | accelerate | Apache-2.0 |
| `tools/personal_training/requirements-train.txt` | bitsandbytes | MIT |

Le licenze di queste dipendenze opzionali sono state lette dai metadati PyPI
dei pacchetti correnti; non sono installate nell'ambiente di sviluppo usato per
l'inventario. In caso di aggiornamento, ricontrollare i metadati del pacchetto.

## Altri componenti

- **Modelli** (LLM GGUF, TTS, diffusione immagini, embedding) e **runtime
  esterni** (`llama.cpp`, Diffusers, Qwen3-TTS, LuxTTS, Piper, server
  compatibili, eseguibili CLI) non sono coperti dalla licenza di OmniLocal AI:
  leggi la licenza di ciascun componente prima dell'uso, in particolare per
  uso commerciale.
- **App di esempio** (`programs/`): ogni app può avere dipendenze e licenze
  proprie; vedi i rispettivi manifest e file `LICENSE`.
- **Estensione Chrome** (`chrome-extension/`): codice del progetto, salvo
  diverse indicazioni nei file.

## Rigenerare questo inventario

Con le dipendenze installate in `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pip install pip-licenses
.\.venv\Scripts\python.exe -m piplicenses --format=markdown
# per ogni lock: filtrare i pacchetti di requirements.lock, requirements-audio.lock,
# requirements-dev.lock e riportare versione e licenza

cd frontend
npx.cmd license-checker --production --json
cd ..\programs\expense-tracker
npx.cmd license-checker --production --json
```

Verificare sempre i finding di sicurezza con gli altri audit in
[docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md).
