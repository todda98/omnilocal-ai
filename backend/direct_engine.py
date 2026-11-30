import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding='utf-8')

import os
import time
import json
import argparse
import faulthandler
from typing import Optional, List, Dict, Any

faulthandler.enable(file=sys.stderr, all_threads=False)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

try:
    from config import get_all_models_dirs, load_config, get_comfy_dir
    COMFY_DIR = get_comfy_dir()
    AUTO_SEARCH_DIRS = [str(d) for d in get_all_models_dirs()]
except Exception:
    COMFY_DIR = os.environ.get("COMFYUI_DIR")
    AUTO_SEARCH_DIRS = []

if COMFY_DIR and os.path.isdir(COMFY_DIR) and COMFY_DIR not in sys.path:
    sys.path.insert(0, COMFY_DIR)

if os.name == "nt":
    os.environ.setdefault("MIMALLOC_PURGE_DELAY", "0")
    if os.environ.get("CUDA_VISIBLE_DEVICES") is None:
        os.environ["CUDA_VISIBLE_DEVICES"] = "0"

# Usa cudaMallocAsync come ComfyUI Desktop ed evita parametri legacy incompatibili
if "cudaMallocAsync" not in os.environ.get("PYTORCH_CUDA_ALLOC_CONF", ""):
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "backend:cudaMallocAsync"

# Inizializza DynamicVRAM (comfy_aimdo) PRIMA di importare torch per evitare access violation
# su Windows 16 GB RAM quando safetensors mappa modelli >8 GB in CPU RAM.
_aimdo_preinit = False
try:
    import comfy_aimdo.control
    try:
        comfy_aimdo.control.init(simple_vram_headroom=2 * (1024 ** 3), nvml_pressure=True)
    except TypeError:
        try:
            comfy_aimdo.control.init(simple_vram_headroom=2 * (1024 ** 3))
        except TypeError:
            comfy_aimdo.control.init()
    _aimdo_preinit = True
except Exception:
    pass

import torch
import numpy as np
from PIL import Image
import gc

import comfy.ops
import comfy.model_management
import comfy.memory_management
import comfy.model_patcher
import comfy.sd
import comfy.sample
import comfy.utils

if _aimdo_preinit and comfy.model_management.is_nvidia():
    try:
        _aimdo_devs = False
        try:
            _aimdo_devs = comfy_aimdo.control.init_devices(
                (d.index, 2 * (1024 ** 3)) for d in comfy.model_management.get_all_torch_devices()
            )
        except TypeError:
            _aimdo_devs = comfy_aimdo.control.init_devices(
                d.index for d in comfy.model_management.get_all_torch_devices()
            )
        if _aimdo_devs:
            comfy_aimdo.control.set_log_warning()
            comfy.model_patcher.CoreModelPatcher = comfy.model_patcher.ModelPatcherDynamic
            comfy.memory_management.aimdo_enabled = True
    except Exception:
        pass

import node_helpers
import math

def find_model_file(candidates: list, subdirs: list, custom_dir: str = None) -> Optional[str]:
    """Cerca un file di pesi tra i percorsi configurati o rilevati automaticamente."""
    search_dirs = []
    if custom_dir and os.path.isdir(custom_dir):
        search_dirs.append(custom_dir)
    for d in AUTO_SEARCH_DIRS:
        if d and d not in search_dirs:
            search_dirs.append(d)
    home = os.path.expanduser("~")
    for fallback in [
        os.path.join(home, "AppData", "Local", "Comfy-Desktop", "ComfyUI-Shared", "models"),
        os.path.join(home, "ComfyUI", "models"),
        "models"
    ]:
        if fallback not in search_dirs:
            search_dirs.append(fallback)
    
    for base in search_dirs:
        if not os.path.isdir(base):
            continue
        for sub in subdirs:
            for cand in candidates:
                full = os.path.join(base, sub, cand) if sub else os.path.join(base, cand)
                if os.path.isfile(full):
                    return full
                direct_cand = os.path.join(base, cand)
                if os.path.isfile(direct_cand):
                    return direct_cand
    return None

def emit(event_type: str, **kwargs):
    payload = {"type": event_type, "ts": time.strftime("%H:%M:%S"), **kwargs}
    print(f"__EVENT__{json.dumps(payload)}", flush=True)

def run_diffusion_engine(
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    steps: int,
    cfg: float,
    seed: int,
    output_path: str,
    input_image_path: str = None,
    denoise: float = 1.0,
    model_name: str = "qwen-image-2.1",
    models_dir: str = None
):
    is_krea = "krea" in str(model_name).lower()

    if is_krea:
        emit("status", phase="init", message="Inizializzazione VRAM per Krea 2 Turbo FP8...")
        unet_path = find_model_file(["krea2_turbo_fp8_scaled.safetensors", "Krea2-Turbo-bf16.safetensors"], ["diffusion_models", "unet"], models_dir)
        clip_path = find_model_file(["qwen3vl_4b_fp8_scaled.safetensors", "qwen3vl_4b_bf16.safetensors"], ["text_encoders", "clip"], models_dir)
        vae_path = find_model_file(["qwen_image_vae.safetensors", "ae.safetensors"], ["vae"], models_dir)
        clip_type = getattr(comfy.sd.CLIPType, "KREA2")
    else:
        emit("status", phase="init", message="Inizializzazione VRAM per Qwen Image 2.1 INT8...")
        unet_path = find_model_file(["qwen_image_2.1_int8_convrot.safetensors", "qwen_image_2.1_convrot_fp8.safetensors"], ["diffusion_models", "unet"], models_dir)
        clip_path = find_model_file(["qwen3vl_8b_int8_convrot.safetensors", "qwen3vl_8b_bf16.safetensors"], ["text_encoders", "clip"], models_dir)
        vae_path = find_model_file(["qwen_image_2.1_vae_bf16.safetensors", "qwen_image_vae.safetensors"], ["vae"], models_dir)
        clip_type = getattr(comfy.sd.CLIPType, "QWEN_IMAGE", comfy.sd.CLIPType.STABLE_DIFFUSION)

    for name, p in [("Diffusion Model", unet_path), ("Text Encoder", clip_path), ("VAE", vae_path)]:
        if not p or not os.path.isfile(p):
            raise FileNotFoundError(f"File modello '{name}' non trovato nelle cartelle configurate.")

    # 1. Elaborazione Immagine di riferimento (se fornita) e codifica VAE iniziale
    ref_latents = []
    images_vl = []
    w, h = width, height

    if input_image_path and os.path.isfile(input_image_path):
        emit("status", phase="processing_input_image", message=f"Caricamento immagine di riferimento ({os.path.basename(input_image_path)})...")
        pil_img = Image.open(input_image_path).convert("RGB")
        img_tensor = torch.from_numpy(np.array(pil_img).astype(np.float32) / 255.0).unsqueeze(0)  # [1, H, W, 3]
        samples = img_tensor.movedim(-1, 1)  # [1, 3, H, W]

        # Calcolo dimensioni ottimali rispettando il budget di 1.0 MP (1024x1024) per non saturare la VRAM
        target_area = min(width * height, 1024 * 1024)
        orig_w = samples.shape[3]
        orig_h = samples.shape[2]
        ratio = orig_w / orig_h if orig_h > 0 else 1.0
        w = round(math.sqrt(target_area * ratio) / 32) * 32
        h = round(math.sqrt(target_area / ratio) / 32) * 32
        while (w * h) > (1024 * 1024):
            if w >= h:
                w -= 32
            else:
                h -= 32
        w, h = max(64, w), max(64, h)

        if (w, h) == (samples.shape[3], samples.shape[2]):
            s = img_tensor
        else:
            s = comfy.utils.common_upscale(samples, w, h, "lanczos", "disabled").movedim(1, -1)

        rgb = s[:, :, :, :3]
        images_vl.append(rgb)

        vae_name = os.path.basename(vae_path)
        emit("status", phase="loading_vae", message=f"Caricamento VAE per codifica immagine ({vae_name})...")
        vae_sd, vae_metadata = comfy.utils.load_torch_file(vae_path, return_metadata=True)
        vae_init = comfy.sd.VAE(sd=vae_sd, metadata=vae_metadata)
        vae_init.throw_exception_if_invalid()
        encoded_ref = vae_init.encode(s)
        ref_latents.append(encoded_ref)
        del vae_sd, vae_metadata, vae_init, s, samples, img_tensor, pil_img
        comfy.model_management.unload_all_models()
        comfy.model_management.cleanup_models()
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        comfy.model_management.soft_empty_cache()

    # 2. Caricamento Text Encoder & Elaborazione Prompt
    clip_name = os.path.basename(clip_path)
    emit("status", phase="loading_encoder", message=f"Caricamento Text Encoder ({clip_name})...")
    clip = comfy.sd.load_clip(ckpt_paths=[clip_path], clip_type=clip_type)

    if input_image_path and os.path.isfile(input_image_path):
        if not is_krea:
            emit("status", phase="encoding_prompt", message="Tokenizzazione prompt multimodale con riferimento visivo...")
            vl_prompt = prompt if "<image1>" in prompt else f"Modify <image1>: {prompt}"
            pos_tokens = clip.tokenize(vl_prompt, images=images_vl, keep_vision=False, prevent_empty_text=True)
            positive = clip.encode_from_tokens_scheduled(pos_tokens)

            neg_tokens = clip.tokenize(negative_prompt or "", images=images_vl, keep_vision=False, prevent_empty_text=True)
            negative = clip.encode_from_tokens_scheduled(neg_tokens)

            positive = node_helpers.conditioning_set_values(positive, {"reference_latents": ref_latents}, append=True)
            negative = node_helpers.conditioning_set_values(negative, {"reference_latents": ref_latents}, append=True)
        else:
            emit("status", phase="encoding_prompt", message="Elaborazione prompt per Krea 2 Turbo...")
            pos_tokens = clip.tokenize(prompt, images=[], keep_vision=True, prevent_empty_text=True)
            positive = clip.encode_from_tokens_scheduled(pos_tokens)
            neg_tokens = clip.tokenize(negative_prompt or "", images=[], keep_vision=True, prevent_empty_text=True)
            negative = clip.encode_from_tokens_scheduled(neg_tokens)
    else:
        emit("status", phase="encoding_prompt", message="Elaborazione e tokenizzazione prompt condizionato...")
        pos_tokens = clip.tokenize(prompt, images=[], keep_vision=True, prevent_empty_text=True)
        positive = clip.encode_from_tokens_scheduled(pos_tokens)

        neg_tokens = clip.tokenize(negative_prompt or "", images=[], keep_vision=True, prevent_empty_text=True)
        negative = clip.encode_from_tokens_scheduled(neg_tokens)

    # Libera il Text Encoder (4.8 GB) prima di caricare il Diffusion Model
    try:
        del clip, pos_tokens, neg_tokens
    except Exception:
        pass
    comfy.model_management.unload_all_models()
    comfy.model_management.cleanup_models()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    comfy.model_management.soft_empty_cache()

    # 3. Caricamento DiT Diffusion Model
    dit_name = os.path.basename(unet_path)
    emit("status", phase="loading_model", message=f"Caricamento Diffusion Model ({dit_name})...")
    model = comfy.sd.load_diffusion_model(unet_path)

    # Su Qwen-Image 2.1 con immagini ad alta risoluzione, usa prefix cache INT8 per dimezzare i consumi VRAM
    if not is_krea and hasattr(model, "model_options"):
        t_opts = model.model_options.setdefault("transformer_options", {})
        t_opts.setdefault("qwen_image21_cache", {"device": "auto", "dtype": "int8"})

    # 4. Inizializzazione Latente e Rumore
    emit("status", phase="preparing_latent", message=f"Preparazione spazio latente ({w}x{h})...")
    downscale = 8 if is_krea else 16
    latent_channels = 16 if is_krea else 64
    if hasattr(model, "get_model_object"):
        lf = model.get_model_object("latent_format")
        if lf:
            if hasattr(lf, "latent_channels"):
                latent_channels = lf.latent_channels
            if hasattr(lf, "spacial_downscale_ratio"):
                downscale = lf.spacial_downscale_ratio

    if input_image_path and os.path.isfile(input_image_path) and denoise < 1.0 and len(ref_latents) > 0:
        latent_tensor = ref_latents[0]
        latent_tensor = comfy.sample.fix_empty_latent_channels(model, latent_tensor)
    else:
        latent_tensor = torch.zeros(
            [1, latent_channels, h // downscale, w // downscale],
            device=comfy.model_management.intermediate_device(),
            dtype=comfy.model_management.intermediate_dtype()
        )
        latent_tensor = comfy.sample.fix_empty_latent_channels(model, latent_tensor)

    noise = comfy.sample.prepare_noise(latent_tensor, seed, None)

    # 5. Callback di progresso in tempo reale
    last_t = time.time()
    def progress_callback(step, x0, x, total_steps):
        nonlocal last_t
        now = time.time()
        step_dt = round(now - last_t, 2)
        last_t = now
        pct = int((step / total_steps) * 100) if total_steps else 0
        rem_steps = max(0, total_steps - step)
        eta = round(rem_steps * step_dt, 1) if step > 0 else None
        emit("progress", step=step, total_steps=total_steps, pct=pct, step_time=step_dt, eta_seconds=eta)

    emit("status", phase="sampling_started", message=f"Avvio denoising su Tesla V100 (passi: {steps}, denoise: {denoise})...")
    t0 = time.time()
    samples = comfy.sample.sample(
        model=model,
        noise=noise,
        steps=steps,
        cfg=cfg,
        sampler_name="euler",
        scheduler="simple",
        positive=positive,
        negative=negative,
        latent_image=latent_tensor,
        denoise=denoise,
        callback=progress_callback,
        disable_pbar=True,
        seed=seed
    )
    sample_duration = round(time.time() - t0, 1)

    # Libera il Diffusion Model (12.2 GB) per garantire 100% RAM e VRAM libera per la decodifica VAE
    try:
        del model, noise, latent_tensor, positive, negative
    except Exception:
        pass
    comfy.model_management.unload_all_models()
    comfy.model_management.cleanup_models()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    comfy.model_management.soft_empty_cache()

    # 6. Caricamento VAE e Decodifica
    vae_name = os.path.basename(vae_path)
    emit("status", phase="decoding_vae", message=f"Caricamento VAE per decodifica finale ({vae_name})...")
    vae_sd, vae_metadata = comfy.utils.load_torch_file(vae_path, return_metadata=True)
    vae = comfy.sd.VAE(sd=vae_sd, metadata=vae_metadata)
    vae.throw_exception_if_invalid()
    del vae_sd, vae_metadata
    gc.collect()

    emit("status", phase="decoding_vae", message="Decodifica finale VAE in pixel space...")
    dec_t0 = time.time()
    latent_data = samples["samples"] if isinstance(samples, dict) else samples
    if hasattr(latent_data, "is_nested") and latent_data.is_nested:
        latent_data = latent_data.unbind()[0]

    vae_dim = getattr(vae, "latent_dim", 2)
    if vae_dim == 3 and latent_data.ndim == 4:
        latent_data = latent_data.unsqueeze(2)
    elif vae_dim == 2 and latent_data.ndim == 5:
        latent_data = latent_data.squeeze(2)

    images = vae.decode(latent_data)

    del vae
    comfy.model_management.unload_all_models()
    comfy.model_management.cleanup_models()
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    comfy.model_management.soft_empty_cache()

    if len(images.shape) == 5:
        images = images.reshape(-1, images.shape[-3], images.shape[-2], images.shape[-1])
    dec_duration = round(time.time() - dec_t0, 1)

    # 8. Salvataggio Immagine
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    img_np = 255.0 * images[0].detach().cpu().numpy()
    if img_np.shape[-1] >= 3:
        img_np = img_np[:, :, :3]
    img_pil = Image.fromarray(np.clip(img_np, 0, 255).astype(np.uint8))
    img_pil.save(output_path)

    emit(
        "done",
        output_path=output_path,
        width=w,
        height=h,
        steps=steps,
        sample_seconds=sample_duration,
        decode_seconds=dec_duration,
        total_seconds=round(time.time() - t0 + dec_duration, 1)
    )

run_qwen_image_21 = run_diffusion_engine

def main():
    parser = argparse.ArgumentParser(description="Standalone INT8 Diffusion Engine (Reverse Engineered ComfyUI Core)")
    parser.add_argument("--model", type=str, default="qwen-image-2.1", help="Model ID")
    parser.add_argument("--prompt", type=str, required=True, help="Positive prompt text")
    parser.add_argument("--negative-prompt", type=str, default="", help="Negative prompt text")
    parser.add_argument("--width", type=int, default=1024, help="Image width")
    parser.add_argument("--height", type=int, default=1024, help="Image height")
    parser.add_argument("--steps", type=int, default=25, help="Number of sampling steps")
    parser.add_argument("--cfg", type=float, default=1.0, help="CFG guidance scale")
    parser.add_argument("--seed", type=int, default=42, help="Seed")
    parser.add_argument("--output", type=str, required=True, help="Destination PNG file path")
    parser.add_argument("--input-image", type=str, default=None, help="Reference input image path for img2img / editing")
    parser.add_argument("--denoise", type=float, default=1.0, help="Denoising strength (0.0 to 1.0)")
    parser.add_argument("--models-dir", type=str, default=None, help="Custom models root directory")

    args = parser.parse_args()

    try:
        run_diffusion_engine(
            prompt=args.prompt,
            negative_prompt=args.negative_prompt,
            width=args.width,
            height=args.height,
            steps=args.steps,
            cfg=args.cfg,
            seed=args.seed,
            output_path=args.output,
            input_image_path=args.input_image,
            denoise=args.denoise,
            model_name=args.model,
            models_dir=args.models_dir
        )
    except Exception as e:
        import traceback
        emit("error", error=f"{str(e)}\n{traceback.format_exc()}")
        sys.exit(1)

if __name__ == "__main__":
    main()
