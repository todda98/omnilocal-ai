"""
OmniLocal AI - Standalone Prompt Enhancer Utility
Pulisce eventuali blocchi <think> / ragionamenti e può espandere un'idea grezza
in un prompt fotografico ricco tramite il server LLM locale (zero dipendenze ComfyUI).
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import re
import os
import json
import argparse
import httpx

_THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_THINK_TAGS = re.compile(r"</?think>|<\|channel>\w*\n?|<channel\|>|<\|turn>\w*\n?", re.IGNORECASE)

ENHANCER_SYSTEM_PROMPT = (
    "You are an expert prompt writer for AI image generators (Qwen-Image 2.1, Krea 2, FLUX.2). "
    "Turn the user's idea below into one rich English photographic prompt.\n\n"
    "Keep faith with the idea. Describe what the light is doing and what the surfaces are made of. "
    "Avoid buzzwords like beautiful, masterpiece, premium or 8k.\n"
    "Your first words must name the medium: a photograph (or 3D render, illustration if specified).\n"
    "Write ONE flowing paragraph of plain English, between 60 and 110 words, in ordinary sentences. "
    "No title, no preamble, no commentary, no quotes, no closing remark."
)


def strip_reasoning(text: str) -> str:
    if not isinstance(text, str):
        return ""

    out = _THINK_BLOCK.sub("", text)
    if "</think>" in out.lower():
        out = re.split(r"</think>", out, flags=re.IGNORECASE)[-1]

    out = _THINK_TAGS.sub("", out).strip()

    reasoning_cues = ["need consider", "developer:", "user idea:", "the user wants", "thinking process:", "analysis:"]
    lower_out = out.lower()

    triggers = [
        "a photograph of", "a photo of", "a cinematic", "a high-detail",
        "an image of", "a portrait of", "a 3d render of", "an illustration of",
        "a dramatic", "a serene", "a vibrant", "a close-up",
    ]

    best_start = -1
    for trigger in triggers:
        pos = lower_out.find(trigger)
        if pos != -1 and (best_start == -1 or pos < best_start):
            best_start = pos

    if best_start != -1:
        out = out[best_start:].strip()
    else:
        for cue in reasoning_cues:
            if cue in out.lower():
                paragraphs = [p.strip() for p in out.split("\n\n") if p.strip()]
                clean_paragraphs = [p for p in paragraphs if not any(c in p.lower() for c in reasoning_cues)]
                if clean_paragraphs:
                    out = clean_paragraphs[-1]
                break

    out = re.sub(r"^(?:prompt|here is the prompt|enhanced prompt|output):\s*", "", out, flags=re.IGNORECASE).strip()
    if (out.startswith('"') and out.endswith('"')) or (out.startswith("'") and out.endswith("'")):
        out = out[1:-1].strip()

    return out.strip()


def enhance_user_prompt(idea: str, target_model: str = "krea", llama_url: str = None) -> str:
    base_url = (llama_url or os.environ.get("LLAMA_SERVER_URL") or "http://127.0.0.1:8080").rstrip("/")
    payload = {
        "messages": [
            {"role": "system", "content": ENHANCER_SYSTEM_PROMPT},
            {"role": "user", "content": f"TARGET ENGINE: {target_model}\nIDEA:\n{idea.strip()}"},
        ],
        "temperature": 0.4,
        "max_tokens": 220,
        "stream": False,
    }
    resp = httpx.post(f"{base_url}/v1/chat/completions", json=payload, timeout=30.0)
    resp.raise_for_status()
    data = resp.json()
    raw = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    cleaned = strip_reasoning(raw)
    if not cleaned:
        raise RuntimeError("Risposta vuota dal modello LLM locale.")
    return cleaned


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--idea", required=True, help="Idea prompt da migliorare")
    parser.add_argument("--target", default="krea", help="Modello target")
    parser.add_argument("--llama-url", default=None, help="URL llama-server")
    args = parser.parse_args()

    try:
        res = enhance_user_prompt(args.idea, args.target, args.llama_url)
        print(json.dumps({"success": True, "enhanced_prompt": res}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"success": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)
