# Third-party notices — dipendenze dirette

Questo documento riporta l'inventario delle **dipendenze dirette** dichiarate
dai manifest del progetto e le relative licenze rilevate dai metadati dei
pacchetti installati (ambiente di sviluppo alla data dell'ultimo aggiornamento
di questo file). Non è un elenco completo delle dipendenze transitive: per
queste fanno fede `frontend/package-lock.json`, `backend/requirements*.txt`,
`desktop/requirements-desktop.txt` e `tools/personal_training/requirements-train.txt`.

L'elenco è stato preparato manualmente perché nell'ambiente non erano
disponibili `pip-licenses` né `license-checker`; va rigenerato con strumenti
automatici quando si aggiornano le dipendenze. Le licenze dei pacchetti
restano quelle dei rispettivi titolari; in caso di conflitto vale il testo
della licenza del singolo pacchetto.

## Backend Python principale (`backend/requirements.txt`)

| Pacchetto | Licenza |
| --- | --- |
| fastapi | MIT |
| uvicorn | BSD-3-Clause |
| httpx | BSD-3-Clause |
| pydantic | MIT |
| psutil | BSD-3-Clause |
| pillow | MIT-CMU |
| safetensors | Apache-2.0 |
| numpy | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| websockets | BSD-3-Clause |
| yt-dlp | Unlicense |
| mcp | MIT |

## Backend Python opzionale e di sviluppo

| Profilo / file | Pacchetto | Licenza |
| --- | --- | --- |
| `backend/requirements-audio.txt` | av | BSD-3-Clause |
| `backend/requirements-dev.txt` | pytest | MIT |
| `backend/requirements-dev.txt` | pytest-cov | MIT |
| `desktop/requirements-desktop.txt` | pywebview | v. `desktop/requirements-desktop.txt` |
| `desktop/requirements-desktop.txt` | pystray | v. `desktop/requirements-desktop.txt` |
| `desktop/requirements-desktop.txt` | pillow | MIT-CMU |
| `desktop/requirements-desktop.txt` | pyinstaller | v. `desktop/requirements-desktop.txt` |
| `tools/personal_training/requirements-train.txt` | unsloth, unsloth_zoo, trl, peft, datasets, transformers, accelerate, bitsandbytes | v. i rispettivi pacchetti |

Le dipendenze opzionali desktop e training non erano installate
nell'ambiente usato per questo inventario: la licenza va verificata
direttamente nel pacchetto o nell'ambiente in cui viene eseguita
l'installazione.

## Frontend (`frontend/package.json`)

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
| @types/node | MIT |
| @types/qrcode | MIT |
| @types/react | MIT |
| @types/react-dom | MIT |
| @vitejs/plugin-react | MIT |
| oxlint | MIT |
| typescript | Apache-2.0 |
| vite | MIT |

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
