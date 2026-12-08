# OmniLocal AI Web Companion (Estensione Chrome / Edge MV3)

Questa estensione aggiunge un **pannello laterale stile Antigravity** su Chrome o Microsoft Edge collegato al tuo server OmniLocal (`http://127.0.0.1:8000`) e compatibile con **qualsiasi modello** attivo nelle impostazioni di OmniLocal (Qwen4 su Strata, GGUF locale, OpenRouter, OpenAI, Claude, Gemini).

## Funzionalità
- **Chat diretta in Side Panel** sopra qualsiasi pagina web aperta.
- **Includi testo/URL o selezione** della scheda corrente in 1 click.
- **Cattura screenshot PNG** della scheda visibile (inviato in input vision ai modelli multimodali e salvato in `scratch/_uploads/` con fallback automatico per i modelli solo-testo).
- **Invia a Web UI:** invia pagina + screenshot alla tab principale di OmniLocal così puoi allegarli nella chat principale.

## Installazione in 3 passaggi
1. Apri `chrome://extensions` (oppure `edge://extensions`).
2. Attiva **Modalità sviluppatore** (in alto a destra).
3. Clicca **Carica estensione non pacchettizzata** (`Load unpacked`) e seleziona la cartella:
   `omnilocal.ai/chrome-extension`
