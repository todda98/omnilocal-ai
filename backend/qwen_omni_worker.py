"""
OmniLocal AI - Qwen2.5-Omni Native End-to-End Voice Worker
Eseguito nell'ambiente CUDA `engines/media_venv` per elaborare input audio diretto
e generare risposta testuale + sintesi vocale nativa end-to-end (`return_audio=True`).
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if os.name == "nt":
    os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")

import base64
import gc
import io
import json
import threading
import time
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

QWEN_OMNI_IDENTITY = (
    "You are Qwen, a virtual human developed by the Qwen Team, Alibaba Group, "
    "capable of perceiving auditory and visual inputs, as well as generating text and speech."
)


_EMIT_LOCK = threading.Lock()


def _emit(payload: Dict[str, Any]) -> None:
    with _EMIT_LOCK:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _read_wav_mono_16k(wav_path: str) -> np.ndarray:
    """Legge un file WAV 16kHz PCM mono preparato dal backend e lo converte in float32 [-1, 1]."""
    with wave.open(wav_path, "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        arr = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0

    if n_channels > 1:
        arr = arr.reshape(-1, n_channels).mean(axis=1)
    return arr.astype(np.float32, copy=False)


def _encode_wav_24k_b64(wav_tensor_or_arr: Any, sample_rate: int = 24000) -> str:
    """Converte la forma d'onda float restituita da Token2Wav in WAV PCM int16 codificato Base64."""
    if hasattr(wav_tensor_or_arr, "detach"):
        arr = wav_tensor_or_arr.detach().cpu().float().numpy()
    else:
        arr = np.asarray(wav_tensor_or_arr, dtype=np.float32)

    arr = np.nan_to_num(arr, nan=0.0, posinf=1.0, neginf=-1.0).reshape(-1)
    if arr.size == 0:
        return ""

    peak = float(np.max(np.abs(arr)))
    if peak > 1.0:
        arr = arr / peak
    pcm16 = np.clip(arr * 32767.0, -32768.0, 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(pcm16.tobytes())
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _resolve_cached_snapshot(repo_id: str) -> Optional[str]:
    """Cerca uno snapshot locale completo di Qwen-Omni nella cache HuggingFace."""
    folder_name = f"models--{repo_id.replace('/', '--')}"
    candidates: List[Path] = []
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        candidates.append(Path(hf_home) / "hub" / folder_name / "snapshots")
    candidates.extend([
        Path.home() / ".cache" / "huggingface" / "hub" / folder_name / "snapshots",
    ])
    for snap_root in candidates:
        if not snap_root.is_dir():
            continue
        for snap in sorted(snap_root.glob("*"), key=lambda p: p.stat().st_mtime, reverse=True):
            if (snap / "config.json").is_file() and (
                any(snap.glob("*.safetensors")) or (snap / "model.safetensors.index.json").is_file()
            ):
                return str(snap)
    return None


def main() -> None:
    model = None
    processor = None
    loaded_model_id: Optional[str] = None

    _emit({"ready": True, "loaded": False})

    def _unload() -> None:
        nonlocal model, processor, loaded_model_id
        try:
            if model is not None:
                del model
            if processor is not None:
                del processor
        finally:
            model = None
            processor = None
            loaded_model_id = None
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
                    torch.cuda.ipc_collect()
            except Exception:
                pass

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        req_id = None
        try:
            req = json.loads(raw)
            req_id = req.get("id")
            op = req.get("op") or ""

            if op == "quit":
                _unload()
                _emit({"id": req_id, "ok": True})
                break

            if op == "unload":
                _unload()
                _emit({"id": req_id, "ok": True, "loaded": False})
                continue

            if op == "warmup":
                target_id = str(req.get("model_id") or "Qwen/Qwen2.5-Omni-3B").strip()
                if model is not None and loaded_model_id == target_id:
                    _emit({
                        "id": req_id,
                        "ok": True,
                        "loaded": True,
                        "model_id": loaded_model_id,
                        "message": f"{target_id} già pronto su GPU.",
                    })
                    continue

                _unload()
                _emit({
                    "event": "progress",
                    "req_id": req_id,
                    "progress_pct": 10,
                    "message": f"Verifica / download modello {target_id} su D:\\huggingface...",
                })

                local_snap = _resolve_cached_snapshot(target_id)
                if not local_snap:
                    from huggingface_hub import snapshot_download

                    local_snap = snapshot_download(
                        repo_id=target_id,
                        resume_download=True,
                    )

                _emit({
                    "event": "progress",
                    "req_id": req_id,
                    "progress_pct": 70,
                    "message": f"Caricamento processor e tokenizer {target_id}...",
                })

                import torch
                from transformers import Qwen2_5OmniForConditionalGeneration, Qwen2_5OmniProcessor

                processor = Qwen2_5OmniProcessor.from_pretrained(local_snap, local_files_only=True)

                _emit({
                    "event": "progress",
                    "req_id": req_id,
                    "progress_pct": 82,
                    "message": f"Caricamento pesi Thinker-Talker {target_id} su GPU del server...",
                })

                # GPU del server (Volta SM 7.0): FP16 nativo + SDPA su GPU 0 (no BF16 / FlashAttn2 / pipe tqdm).
                # `quant` opzionale ("int8"/"int4"): quantizzazione bitsandbytes dei layer lineari,
                # per far stare il Thinker-Talker nella VRAM libera insieme ad altri motori (es. Strata).
                has_cuda = torch.cuda.is_available()
                load_dtype = torch.float16 if has_cuda else torch.float32
                quant = str(req.get("quant") or "").strip().lower()
                load_kwargs: Dict[str, Any] = {
                    "device_map": {"": "cuda:0"} if has_cuda else None,
                    "low_cpu_mem_usage": True,
                    "attn_implementation": "sdpa",
                    "local_files_only": True,
                }
                if quant in ("int8", "int4") and has_cuda:
                    from transformers import BitsAndBytesConfig
                    if quant == "int8":
                        bnb_cfg = BitsAndBytesConfig(load_in_8bit=True)
                    else:
                        bnb_cfg = BitsAndBytesConfig(
                            load_in_4bit=True,
                            bnb_4bit_quant_type="nf4",
                            bnb_4bit_compute_dtype=load_dtype,
                        )
                    load_kwargs["quantization_config"] = bnb_cfg
                    _emit({
                        "event": "progress",
                        "req_id": req_id,
                        "progress_pct": 84,
                        "message": f"Caricamento pesi Thinker-Talker {target_id} con quantizzazione {quant} su GPU del server...",
                    })
                else:
                    load_kwargs["dtype"] = load_dtype
                # Heartbeat: from_pretrained puo' restare minuti su questo passo
                # (quantizzazione/allocazione GPU) senza eventi: senza battito
                # la UI resta ferma all'84% per sempre, anche se lavora.
                _stop_hb = threading.Event()

                def _hb() -> None:
                    pct = 84 if quant in ("int8", "int4") else 82
                    while not _stop_hb.wait(15):
                        pct = min(94, pct + 2)
                        _emit({
                            "event": "progress",
                            "req_id": req_id,
                            "progress_pct": pct,
                            "message": f"Caricamento pesi Thinker-Talker {target_id} in corso ({pct}%)...",
                        })

                threading.Thread(target=_hb, daemon=True, name="omni-load-hb").start()
                try:
                    model = Qwen2_5OmniForConditionalGeneration.from_pretrained(local_snap, **load_kwargs)
                finally:
                    _stop_hb.set()

                _emit({
                    "event": "progress",
                    "req_id": req_id,
                    "progress_pct": 95,
                    "message": f"Inizializzazione vocoder Token2Wav {target_id}...",
                })
                model.eval()
                loaded_model_id = target_id

                _emit({
                    "id": req_id,
                    "ok": True,
                    "loaded": True,
                    "model_id": loaded_model_id,
                    "quant": quant if quant in ("int8", "int4") else "fp16",
                    "message": f"{loaded_model_id} pronto sulla GPU.",
                })
                continue

            if op == "chat":
                if model is None or processor is None:
                    _emit({"id": req_id, "error": "Modello Qwen-Omni non ancora caricato in VRAM."})
                    continue

                t0 = time.perf_counter()
                audio_wav_path = str(req.get("audio_wav_path") or "").strip()
                user_text = str(req.get("text") or "").strip()
                generate_audio = bool(req.get("generate_audio", True))
                speaker = str(req.get("speaker") or "Chelsie").strip()
                if speaker not in ("Chelsie", "Ethan"):
                    speaker = "Chelsie"
                max_new_tokens = int(req.get("max_new_tokens") or 320)
                history = req.get("history") or []
                language = str(req.get("language") or "it").strip().lower()
                extra_sys = str(req.get("system_prompt") or "").strip()

                lang_directives = {
                    "it": ("Rispondi sempre e SOLO in Italiano naturale parlato (2-4 frasi chiare), mai in cinese o altre lingue.", "(Rispondi esclusivamente in Italiano naturale, mai in cinese.)"),
                    "en": ("Always reply ONLY in natural spoken English (2-4 clear sentences), never in Chinese or other languages.", "(Reply exclusively in natural English, never in Chinese.)"),
                    "es": ("Responde siempre y SOLO en español natural hablado (2-4 frases claras), nunca en chino.", "(Responde exclusivamente en español, nunca en chino.)"),
                    "fr": ("Réponds toujours et UNIQUEMENT en français naturel parlé (2-4 phrases claires), jamais en chinois.", "(Réponds uniquement en français, jamais en chinois.)"),
                    "de": ("Antworte immer und NUR auf natürlichem Deutsch (2-4 klare Sätze), niemals auf Chinesisch.", "(Antworte ausschließlich auf Deutsch, niemals auf Chinesisch.)"),
                    "pt": ("Responda sempre e APENAS em português natural falado (2-4 frases claras), nunca em chinês.", "(Responda exclusivamente em português, nunca em chinês.)"),
                    "zh": ("请始终使用自然口语化的中文回复（2-4句清晰的口语表达），不要使用Markdown表格。", "（请只用自然中文回复。）"),
                    "ja": ("常に自然で会話的な日本語のみで返答してください（2〜4文で明確に、中国語は使わないでください）。", "（必ず日本語のみで返答してください。）"),
                    "ko": ("항상 자연스럽고 대화적인 한국어로만 답변하세요(2~4문장, 중국어 사용 금지).", "(반드시 한국어로만 답변하세요.)"),
                    "ru": ("Всегда отвечай ТОЛЬКО на естественном разговорном русском языке (2-4 фразы), без китайского.", "(Отвечай исключительно на русском языке.)"),
                }
                lang_rule, user_lang_lock = lang_directives.get(language, lang_directives["it"])

                sys_text = f"{QWEN_OMNI_IDENTITY}\nCRITICAL LANGUAGE RULE: {lang_rule}"
                if extra_sys:
                    sys_text = f"{sys_text}\n{extra_sys}"

                def _has_unexpected_cjk(txt: str) -> bool:
                    if language in ("zh", "ja", "ko"):
                        return False
                    return any("\u4e00" <= ch <= "\u9fff" for ch in (txt or ""))

                conversation: List[Dict[str, Any]] = [
                    {"role": "system", "content": [{"type": "text", "text": sys_text}]}
                ]

                for h in history[-6:]:
                    role = h.get("role")
                    content = (h.get("content") or "").strip()
                    if role in ("user", "assistant") and content and not _has_unexpected_cjk(content):
                        conversation.append({"role": role, "content": [{"type": "text", "text": content}]})

                user_content: List[Dict[str, Any]] = []
                audio_inputs = None
                if audio_wav_path and os.path.isfile(audio_wav_path):
                    audio_np = _read_wav_mono_16k(audio_wav_path)
                    if audio_np.size > 0:
                        user_content.append({"type": "audio", "audio": audio_wav_path})
                        audio_inputs = [audio_np]
                if user_text:
                    user_content.append({"type": "text", "text": f"{user_text}\n{user_lang_lock}"})
                elif audio_inputs is not None:
                    user_content.append({"type": "text", "text": user_lang_lock})

                if not user_content:
                    _emit({"id": req_id, "error": "Nessun input audio o testo ricevuto."})
                    continue

                conversation.append({"role": "user", "content": user_content})

                import torch

                def _run_once(conv_msgs: List[Dict[str, Any]], greedy: bool = False, streamer=None):
                    prompt_text = processor.apply_chat_template(
                        conv_msgs,
                        add_generation_prompt=True,
                        tokenize=False,
                    )
                    proc_kwargs: Dict[str, Any] = {
                        "text": [prompt_text],
                        "return_tensors": "pt",
                        "padding": True,
                    }
                    if audio_inputs is not None:
                        proc_kwargs["audio"] = audio_inputs
                        proc_kwargs["sampling_rate"] = 16000

                    inputs = processor(**proc_kwargs)
                    target_device = model.device if hasattr(model, "device") else torch.device("cuda" if torch.cuda.is_available() else "cpu")
                    target_dtype = model.dtype if hasattr(model, "dtype") else torch.float16

                    moved_inputs: Dict[str, Any] = {}
                    for k, v in inputs.items():
                        if isinstance(v, torch.Tensor):
                            if v.is_floating_point():
                                moved_inputs[k] = v.to(device=target_device, dtype=target_dtype)
                            else:
                                moved_inputs[k] = v.to(device=target_device)
                        else:
                            moved_inputs[k] = v

                    gen_kw: Dict[str, Any] = {
                        **moved_inputs,
                        "speaker": speaker,
                        "generation_mode": "audio" if generate_audio else "text",
                        "use_audio_in_video": False,
                        "thinker_max_new_tokens": max_new_tokens,
                    }
                    if greedy:
                        gen_kw["thinker_do_sample"] = False
                    if streamer is not None:
                        gen_kw["streamer"] = streamer

                    with torch.inference_mode():
                        gen_out = model.generate(**gen_kw)

                    if isinstance(gen_out, tuple) and len(gen_out) == 2:
                        text_ids, wav_out = gen_out
                    else:
                        text_ids, wav_out = gen_out, None

                    prompt_len = int(moved_inputs["input_ids"].shape[1]) if "input_ids" in moved_inputs else 0
                    gen_tokens = text_ids[:, prompt_len:] if prompt_len > 0 else text_ids
                    dec_txt = processor.batch_decode(
                        gen_tokens,
                        skip_special_tokens=True,
                        clean_up_tokenization_spaces=False,
                    )[0].strip()
                    return dec_txt, wav_out

                # Fase 2: streaming dei token testuali durante la generazione.
                # Il Thinker usa il loop standard di GenerationMixin, quindi il
                # TextIteratorStreamer riceve i token man mano che vengono prodotti.
                # In caso di any problema si torna alla generazione batch (nessun token).
                streamer = None
                if req.get("stream") and language not in ("zh", "ja", "ko"):
                    try:
                        from transformers.streamers import TextIteratorStreamer

                        streamer = TextIteratorStreamer(
                            getattr(processor, "tokenizer", None)
                            or getattr(processor, "text_tokenizer", None),
                            skip_prompt=True,
                            skip_special_tokens=True,
                        )
                    except Exception:
                        streamer = None

                if streamer is not None:
                    result_holder: Dict[str, Any] = {}

                    def _run_stream():
                        try:
                            result_holder["out"] = _run_once(conversation, greedy=False, streamer=streamer)
                        except Exception as stream_err:
                            result_holder["err"] = stream_err

                    stream_thread = threading.Thread(target=_run_stream, daemon=True)
                    stream_thread.start()
                    try:
                        for tok in streamer:
                            if tok:
                                _emit({"id": req_id, "event": "token", "text": tok})
                    except Exception:
                        pass
                    stream_thread.join()
                    if "err" in result_holder:
                        # Il thread di generazione è fallito: riprova in batch senza streamer.
                        reply_text, wav_out = _run_once(conversation, greedy=False)
                    else:
                        reply_text, wav_out = result_holder.get("out") or ("", None)
                else:
                    reply_text, wav_out = _run_once(conversation, greedy=False)

                if _has_unexpected_cjk(reply_text):
                    strict_conv = [
                        {"role": "system", "content": [{"type": "text", "text": f"{sys_text}\nMANDATORY: DO NOT OUTPUT ANY CHINESE CHARACTERS. WRITE ONLY IN {language.upper()}."}]},
                        conversation[-1],
                    ]
                    reply_text, wav_out = _run_once(strict_conv, greedy=True)

                wav_b64 = _encode_wav_24k_b64(wav_out, sample_rate=24000) if wav_out is not None else ""
                dur_ms = round((time.perf_counter() - t0) * 1000)

                _emit({
                    "id": req_id,
                    "ok": True,
                    "text": reply_text,
                    "wav_b64": wav_b64,
                    "sample_rate": 24000,
                    "duration_ms": dur_ms,
                    "model_id": loaded_model_id,
                    "speaker": speaker,
                })
                continue

            _emit({"id": req_id, "error": f"Operazione Qwen-Omni sconosciuta: {op}"})

        except Exception as e:
            _emit({"id": req_id, "error": str(e)})


if __name__ == "__main__":
    main()
