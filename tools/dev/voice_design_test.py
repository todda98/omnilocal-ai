"""Pilota Qwen3-TTS VoiceDesign — voci progettate da descrizioni testuali. Da eseguire con engines/tts_venv."""
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import wave
from pathlib import Path

import numpy as np

REPO = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
OUT = Path(__file__).resolve().parents[2] / "voice_samples"
OUT.mkdir(exist_ok=True)


def resolve_snapshot():
    folder = f"models--{REPO.replace('/', '--')}"
    candidates = []
    hf = os.environ.get("HF_HOME", "").strip()
    if hf:
        candidates.append(Path(hf) / "hub" / folder / "snapshots")
    candidates += [
        Path.home() / ".cache" / "huggingface" / "hub" / folder / "snapshots",
        Path("D:/huggingface/hub") / folder / "snapshots",
    ]
    for root in candidates:
        if not root.is_dir():
            continue
        for snap in sorted(root.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
            if (snap / "config.json").is_file() and (
                any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
            ):
                return str(snap)
    return None


snap = resolve_snapshot()
print("snapshot:", snap, flush=True)
if not snap:
    print("ERRORE: snapshot VoiceDesign non trovato (download completo?)", flush=True)
    sys.exit(1)

import torch
from qwen_tts import Qwen3TTSModel

model = Qwen3TTSModel.from_pretrained(
    snap,
    device_map="cuda:0",
    dtype=torch.float16,
    attn_implementation="sdpa",
)
print("modello VoiceDesign caricato su GPU", flush=True)

TEXT = ("Ciao! Sono la tua assistente vocale. Quando mi fai una domanda, "
        "prima ci penso con attenzione, e poi la mia voce ti legge la risposta. "
        "Tutto qui, sul tuo computer, senza internet.")

DESIGNS = [
    ("vd_1_podcast_caldo",
     "Voce femminile italiana, calda e naturale, ritmo conversazionale da podcast, "
     "pause fluide, leggera enfasi, professionale e affidabile."),
    ("vd_2_radio_maschile",
     "Voce maschile italiana, timbro basso e vellutato, stile radiofonico professionale, "
     "tono calmo e sicuro di sé."),
    ("vd_3_energica",
     "Voce femminile dinamica ed energica, ritmo vivace ma chiaro, "
     "stile speaker radio moderno, sorridente."),
    ("vd_4_audiolibro",
     "Voce femminile calma e riflessiva, stile audiolibro serale, "
     "tono morbido ed intimo, poche enfasi."),
]

for name, design in DESIGNS:
    try:
        wavs, sr = model.generate_voice_design(
            text=TEXT,
            instruct=design,
            language="Italian",
            non_streaming_mode=True,
        )
        arr = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0)
        peak = float(np.max(np.abs(arr)))
        if peak > 1.0:
            arr = arr / peak
        pcm = np.clip(arr * 32767.0, -32768.0, 32767.0).astype(np.int16)
        p = OUT / f"{name}.wav"
        with wave.open(str(p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(int(sr))
            wf.writeframes(pcm.tobytes())
        print(f"OK {p.name} ({sr} Hz, {len(pcm)/sr:.1f}s, {p.stat().st_size} byte)", flush=True)
    except Exception as e:
        print(f"ERRORE {name}: {e}", flush=True)

print("DONE", flush=True)