import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding='utf-8')

import os
import re
import json
import argparse
import time
import torch
import gc

try:
    from config import get_all_models_dirs, load_config
    cfg = load_config()
    AUTO_SEARCH_DIRS = [str(d) for d in get_all_models_dirs()]
except Exception:
    cfg = {}
    AUTO_SEARCH_DIRS = []

home = os.path.expanduser("~")
potential_comfy_dirs = [
    os.environ.get("COMFYUI_DIR", ""),
    os.path.join(home, "AppData", "Local", "Comfy-Desktop", "ComfyUI-Installs", "ComfyUI", "ComfyUI"),
    os.path.join(home, "ComfyUI"),
    "ComfyUI"
]
for cd in potential_comfy_dirs:
    if cd and os.path.isdir(cd) and cd not in sys.path:
        sys.path.insert(0, cd)
        break

try:
    import comfy.sd
    import comfy.model_management
except ImportError:
    pass

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_TAGS = re.compile(r"</?think>|<\|channel>\w*\n?|<channel\|>|<\|turn>\w*\n?", re.IGNORECASE)

def strip_reasoning(text: str) -> str:
    if not isinstance(text, str):
        return ""
    
    out = _THINK_BLOCK.sub("", text)
    if "</think>" in out.lower():
        out = re.split(r"</think>", out, flags=re.IGNORECASE)[-1]
    
    out = _THINK_TAGS.sub("", out).strip()

    # Se il testo contiene ragionamenti del tipo "Need consider developer:", "Thinking Process:", ecc.
    reasoning_cues = ["need consider", "developer:", "user idea:", "the user wants", "thinking process:", "analysis:"]
    lower_out = out.lower()
    
    # Cerca l'inizio reale della descrizione fotografica
    triggers = [
        "a photograph of", "a photo of", "a cinematic", "a high-detail", 
        "an image of", "a portrait of", "a 3d render of", "an illustration of",
        "a dramatic", "a serene", "a vibrant", "a close-up"
    ]
    
    best_start = -1
    for trigger in triggers:
        pos = lower_out.find(trigger)
        if pos != -1:
            if best_start == -1 or pos < best_start:
                best_start = pos
                
    if best_start != -1:
        out = out[best_start:].strip()
    else:
        # Se c'è ancora un marcatore di ragionamento, rimuovilo
        for cue in reasoning_cues:
            if cue in out.lower():
                # Prendi l'ultima riga o l'ultimo paragrafo pulito
                paragraphs = [p.strip() for p in out.split("\n\n") if p.strip()]
                clean_paragraphs = [p for p in paragraphs if not any(c in p.lower() for c in reasoning_cues)]
                if clean_paragraphs:
                    out = clean_paragraphs[-1]
                break

    # Rimuovi prefissi comuni come "Prompt:", "Output:", o virgolette
    out = re.sub(r'^(?:prompt|here is the prompt|enhanced prompt|output):\s*', '', out, flags=re.IGNORECASE).strip()
    if (out.startswith('"') and out.endswith('"')) or (out.startswith("'") and out.endswith("'")):
        out = out[1:-1].strip()

    return out.strip()

def enhance_user_prompt(idea: str, target_model: str = "krea") -> str:
    clip_candidates = [
        "qwen3vl_4b_fp8_scaled.safetensors",
        "qwen3vl_4b_bf16.safetensors",
        "qwen_3_4b.safetensors",
        "qwen3vl_8b_int8_convrot.safetensors"
    ]
    clip_path = None
    search_dirs = list(AUTO_SEARCH_DIRS)
    home = os.path.expanduser("~")
    search_dirs.extend([
        os.path.join(home, "AppData", "Local", "Comfy-Desktop", "ComfyUI-Shared", "models"),
        os.path.join(home, "ComfyUI", "models"),
        "models"
    ])
    for base in search_dirs:
        for sub in ("text_encoders", "clip", ""):
            for cand in clip_candidates:
                p = os.path.join(base, sub, cand) if sub else os.path.join(base, cand)
                if os.path.isfile(p):
                    clip_path = p
                    break
            if clip_path:
                break
        if clip_path:
            break

    if not clip_path:
        raise FileNotFoundError("Nessun encoder leggero trovato nelle cartelle modelli.")

    clip = comfy.sd.load_clip(ckpt_paths=[clip_path], clip_type=comfy.sd.CLIPType.KREA2)

    formula = (
        "You are an expert prompt writer for AI image generators (Krea 2, Qwen-Image). "
        "Turn the idea below into one rich English photographic prompt.\n\n"
        "Keep faith with the idea. Describe what the light is doing and what the surfaces are made of. "
        "Avoid buzzwords like beautiful, masterpiece, premium or 8k.\n"
        "Your first words must name the medium: a photograph (or 3D render, illustration if specified).\n"
        "Write ONE flowing paragraph of plain English, between 60 and 110 words, in ordinary sentences. "
        "No title, no preamble, no commentary, no quotes, no closing remark.\n\n"
        f"IDEA:\n{idea.strip()}\n\n"
        "/no_think"
    )

    tokens = clip.tokenize(formula, skip_template=False, min_length=1, thinking=False)
    gen_ids = clip.generate(
        tokens,
        do_sample=True,
        max_length=250,
        temperature=0.3,
        top_k=64,
        top_p=0.95,
        seed=int(time.time() * 1000) % 2147483647
    )
    raw = clip.decode(gen_ids)
    clean = strip_reasoning(raw)

    # Pulizia modelli e VRAM
    del clip, tokens, gen_ids
    comfy.model_management.unload_all_models()
    comfy.model_management.cleanup_models()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    comfy.model_management.soft_empty_cache()

    if clean.startswith('"') and clean.endswith('"'):
        clean = clean[1:-1].strip()
    if clean.lower().startswith("prompt:"):
        clean = clean[7:].strip()
    return clean

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--idea", required=True, help="Idea prompt da migliorare")
    parser.add_argument("--target", default="krea", help="Modello target")
    args = parser.parse_args()

    try:
        res = enhance_user_prompt(args.idea, args.target)
        print(json.dumps({"success": True, "enhanced_prompt": res}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
