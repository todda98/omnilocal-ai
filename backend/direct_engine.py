"""
OmniLocal AI - Standalone Pure-Diffusers Media Engine
Esegue generazione text-to-image e image-to-image/editing esclusivamente con
PyTorch CUDA + Hugging Face Diffusers + Transformers (zero dipendenze ComfyUI).
"""

import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

import os
import gc
import time
import json
import math
import struct
import inspect
import argparse
import tempfile
import subprocess
import faulthandler
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

faulthandler.enable(file=sys.stderr, all_threads=False)

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

if os.name == "nt":
    os.environ.setdefault("MIMALLOC_PURGE_DELAY", "0")
    os.environ.setdefault("HF_DEACTIVATE_ASYNC_LOAD", "1")
    if os.environ.get("CUDA_VISIBLE_DEVICES") is None:
        os.environ["CUDA_VISIBLE_DEVICES"] = "0"

# Allocatore asincrono CUDA per evitare frammentazione memoria su GPU NVIDIA
if "cudaMallocAsync" not in os.environ.get("PYTORCH_CUDA_ALLOC_CONF", ""):
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "backend:cudaMallocAsync"

import torch
from PIL import Image
import diffusers
from safetensors import safe_open
from media_bootstrap import (
    is_hf_snapshot_healthy,
    is_safetensors_shard_healthy,
    find_local_checkpoint,
    detect_checkpoint_architecture,
)


MODEL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "qwen-image-2.1-turbo": {
        "repo_id": "unsloth/Qwen-Image-2.1",
        "pipeline_cls": "QwenImage21Pipeline",
        "local_transformer_files": ["qwen_image_2.1_turbo_int8_convrot.safetensors"],
        "local_text_encoder_files": ["qwen3vl_8b_int8_convrot.safetensors"],
        "supports_edit": True,
        "uses_true_cfg": True,
    },
    "qwen-image-2.1": {
        "repo_id": "unsloth/Qwen-Image-2.1",
        "pipeline_cls": "QwenImage21Pipeline",
        "local_transformer_files": ["qwen_image_2.1_int8_convrot.safetensors"],
        "local_text_encoder_files": ["qwen3vl_8b_int8_convrot.safetensors"],
        "supports_edit": True,
        "uses_true_cfg": True,
    },
    "z-image-turbo": {
        "repo_id": "Tongyi-MAI/Z-Image-Turbo",
        "pipeline_cls": "ZImagePipeline",
        "local_transformer_files": ["z_image_turbo_bf16.safetensors"],
        "local_text_encoder_files": ["qwen_3_4b.safetensors"],
        "local_vae_files": ["ae.safetensors"],
        "supports_edit": False,
        "uses_true_cfg": False,
    },
    "krea-2-turbo": {
        "repo_id": "Tongyi-MAI/Z-Image-Turbo",
        "pipeline_cls": "ZImagePipeline",
        "local_transformer_files": ["Krea2-Turbo-bf16.safetensors", "z_image_turbo_bf16.safetensors"],
        "local_text_encoder_files": ["qwen_3_4b.safetensors"],
        "local_vae_files": ["ae.safetensors"],
        "supports_edit": False,
        "uses_true_cfg": False,
    },
    "flux.2-klein": {
        "repo_id": "unsloth/FLUX.2-klein-9B",
        "pipeline_cls": "Flux2KleinPipeline",
        "local_transformer_files": ["flux-2-klein-9b.safetensors"],
        "supports_edit": True,
        "uses_true_cfg": False,
    },
    "sdxl-turbo": {
        "repo_id": "stabilityai/sdxl-turbo",
        "pipeline_cls": "StableDiffusionXLPipeline",
        "supports_edit": True,
        "uses_true_cfg": False,
        "prefer_fp16": True,
        "is_turbo": True,
    },
    "sdxl": {
        "repo_id": "stabilityai/stable-diffusion-xl-base-1.0",
        "pipeline_cls": "StableDiffusionXLPipeline",
        "supports_edit": True,
        "uses_true_cfg": False,
        "prefer_fp16": True,
    },
    "realistic-vision-v5.1": {
        "repo_id": "SG161222/Realistic_Vision_V5.1_noVAE",
        "pipeline_cls": "StableDiffusionPipeline",
        "local_filenames": ["Realistic_Vision_V5.1_fp16.safetensors", "Realistic_Vision_V5.1.safetensors"],
        "single_file": True,
        "supports_edit": True,
        "uses_true_cfg": False,
        "prefer_fp16": True,
    },
}


def emit(event_type: str, **kwargs):
    payload = {"type": event_type, "ts": time.strftime("%H:%M:%S"), **kwargs}
    print(f"__EVENT__{json.dumps(payload)}", flush=True)


def _resolve_model_spec(model_name: str, models_dir: Optional[str] = None) -> Dict[str, Any]:
    raw = (model_name or "").strip()
    key = raw.lower()

    # 1) Risoluzione diretta per checkpoint .safetensors/.ckpt locali (prioritaria rispetto ai match per sottostringa)
    ckpt_candidate: Optional[Path] = None
    if os.path.isfile(raw):
        ckpt_candidate = Path(raw)
    elif key.endswith(".safetensors") or key.endswith(".ckpt"):
        ckpt_candidate = find_local_checkpoint([raw], _collect_model_search_dirs(models_dir))

    if ckpt_candidate is not None and ckpt_candidate.is_file():
        arch = detect_checkpoint_architecture(ckpt_candidate)
        if arch == "sdxl":
            return {
                "repo_id": str(ckpt_candidate),
                "pipeline_cls": "StableDiffusionXLPipeline",
                "local_filenames": [ckpt_candidate.name],
                "resolved_single_file": str(ckpt_candidate),
                "single_file": True,
                "supports_edit": True,
                "uses_true_cfg": False,
                "prefer_fp16": True,
            }
        if arch == "sd15":
            return {
                "repo_id": str(ckpt_candidate),
                "pipeline_cls": "StableDiffusionPipeline",
                "local_filenames": [ckpt_candidate.name],
                "resolved_single_file": str(ckpt_candidate),
                "single_file": True,
                "supports_edit": True,
                "uses_true_cfg": False,
                "prefer_fp16": True,
            }
        if arch == "zimage":
            spec_z = dict(MODEL_REGISTRY["z-image-turbo"])
            spec_z["local_transformer_files"] = [ckpt_candidate.name]
            spec_z["resolved_transformer_file"] = str(ckpt_candidate)
            return spec_z
        if arch == "flux2":
            spec_f = dict(MODEL_REGISTRY["flux.2-klein"])
            spec_f["local_transformer_files"] = [ckpt_candidate.name]
            spec_f["resolved_transformer_file"] = str(ckpt_candidate)
            return spec_f
        if arch == "qwen21_convrot":
            spec_q = dict(MODEL_REGISTRY["qwen-image-2.1"])
            spec_q["local_transformer_files"] = [ckpt_candidate.name]
            spec_q["resolved_transformer_file"] = str(ckpt_candidate)
            return spec_q

    # 2) Risoluzione da registry built-in
    if "realistic" in key:
        return dict(MODEL_REGISTRY["realistic-vision-v5.1"])
    if "sdxl" in key and "turbo" in key:
        return dict(MODEL_REGISTRY["sdxl-turbo"])
    if key in ("sdxl", "stabilityai/stable-diffusion-xl-base-1.0"):
        return dict(MODEL_REGISTRY["sdxl"])
    if "z-image" in key or "z_image" in key or "zimage" in key:
        return dict(MODEL_REGISTRY["z-image-turbo"])
    if "krea" in key:
        return dict(MODEL_REGISTRY["krea-2-turbo"])
    if "flux" in key:
        return dict(MODEL_REGISTRY["flux.2-klein"])
    if "qwen" in key and "turbo" in key:
        return dict(MODEL_REGISTRY["qwen-image-2.1-turbo"])
    if "qwen" in key:
        return dict(MODEL_REGISTRY["qwen-image-2.1"])

    return {
        "repo_id": raw,
        "pipeline_cls": None,
        "supports_edit": True,
        "uses_true_cfg": False,
    }


def _collect_model_search_dirs(models_dir: Optional[str] = None) -> List[Path]:
    dirs: List[Path] = []
    if models_dir:
        dirs.append(Path(models_dir))
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        dirs.append(Path(hf_home) / "hub")
    try:
        from config import get_all_models_dirs
        dirs.extend(get_all_models_dirs())
    except Exception:
        pass
    dirs.append(Path.home() / ".cache" / "huggingface" / "hub")
    return dirs


def _find_local_transformer_ckpt(spec: Optional[Dict[str, Any]], models_dir: Optional[str] = None) -> Optional[Path]:
    if not spec:
        return None
    resolved = spec.get("resolved_transformer_file")
    if resolved and os.path.isfile(resolved):
        return Path(resolved)
    if not spec.get("local_transformer_files"):
        return None
    return find_local_checkpoint(spec["local_transformer_files"], _collect_model_search_dirs(models_dir))


def _find_local_text_encoder_ckpt(spec: Optional[Dict[str, Any]], models_dir: Optional[str] = None) -> Optional[Path]:
    if not spec or not spec.get("local_text_encoder_files"):
        return None
    return find_local_checkpoint(spec["local_text_encoder_files"], _collect_model_search_dirs(models_dir))


def _find_local_vae_ckpt(spec: Optional[Dict[str, Any]], models_dir: Optional[str] = None) -> Optional[Path]:
    if not spec or not spec.get("local_vae_files"):
        return None
    return find_local_checkpoint(spec["local_vae_files"], _collect_model_search_dirs(models_dir), min_size_mb=50)


def _find_complete_hf_snapshot(repo_id: str, models_dir: Optional[str] = None, spec: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Cerca uno snapshot Hugging Face locale completo (o ibrido con pesi locali ConvRot/BF16 su disco)."""
    if os.path.isdir(repo_id) and os.path.isfile(os.path.join(repo_id, "model_index.json")):
        return repo_id

    hub_folder = f"models--{repo_id.replace('/', '--')}"
    has_local_tr = _find_local_transformer_ckpt(spec, models_dir=models_dir) is not None
    has_local_te = _find_local_text_encoder_ckpt(spec, models_dir=models_dir) is not None
    has_local_vae = _find_local_vae_ckpt(spec, models_dir=models_dir) is not None
    candidates = _collect_model_search_dirs(models_dir)

    seen = set()
    for base in candidates:
        base_str = str(base)
        if base_str in seen or not base.is_dir():
            continue
        seen.add(base_str)

        repo_dir = base / hub_folder
        if not repo_dir.is_dir():
            repo_dir = base
        snaps_dir = repo_dir / "snapshots"
        if not snaps_dir.is_dir():
            continue

        for snap in sorted(snaps_dir.iterdir(), reverse=True):
            if is_hf_snapshot_healthy(snap, require_transformer=True, require_text_encoder=True, require_vae=True):
                return str(snap)
            if is_hf_snapshot_healthy(
                snap,
                require_transformer=not has_local_tr,
                require_text_encoder=not has_local_te,
                require_vae=not has_local_vae,
            ):
                return str(snap)

    return None


def _has_corrupt_hf_snapshot(
    repo_id: str,
    models_dir: Optional[str] = None,
    require_transformer: bool = True,
    require_text_encoder: bool = True,
    require_vae: bool = True,
) -> bool:
    hub_folder = f"models--{repo_id.replace('/', '--')}"
    candidates = _collect_model_search_dirs(models_dir)
    for base in candidates:
        snaps = (base / hub_folder / "snapshots") if (base / hub_folder).is_dir() else (base / "snapshots")
        if snaps.is_dir():
            for snap in snaps.iterdir():
                if (snap / "model_index.json").is_file() and not is_hf_snapshot_healthy(
                    snap,
                    require_transformer=require_transformer,
                    require_text_encoder=require_text_encoder,
                    require_vae=require_vae,
                ):
                    return True
    return False


def _ensure_local_snapshot(repo_id: str, models_dir: Optional[str] = None, spec: Optional[Dict[str, Any]] = None) -> Tuple[str, bool]:
    snap = _find_complete_hf_snapshot(repo_id, models_dir=models_dir, spec=spec)
    if snap:
        return snap, True
    has_local_tr = _find_local_transformer_ckpt(spec, models_dir=models_dir) is not None
    has_local_te = _find_local_text_encoder_ckpt(spec, models_dir=models_dir) is not None
    has_local_vae = _find_local_vae_ckpt(spec, models_dir=models_dir) is not None
    all_local_weights = has_local_tr and has_local_te and has_local_vae
    saw_corrupt = _has_corrupt_hf_snapshot(
        repo_id,
        models_dir=models_dir,
        require_transformer=not has_local_tr,
        require_text_encoder=not has_local_te,
        require_vae=not has_local_vae,
    )
    from huggingface_hub import snapshot_download
    if all_local_weights:
        emit("status", phase="downloading", message=f"Download metadati/tokenizer leggeri per {repo_id} (~2 MB)...")
        dl_dir = snapshot_download(
            repo_id=repo_id,
            allow_patterns=["model_index.json", "*.json", "*.jinja", "*.txt", "scheduler/*", "tokenizer/*", "transformer/*.json", "text_encoder/*.json", "vae/*.json"],
        )
        return dl_dir, False

    msg = (
        f"Cache locale corrotta o incompleta per {repo_id}: nuovo download pulito da Hugging Face Hub..."
        if saw_corrupt
        else f"Download {repo_id} da Hugging Face Hub..."
    )
    emit("status", phase="downloading", message=msg)
    dl_dir = snapshot_download(repo_id=repo_id, force_download=saw_corrupt)
    return dl_dir, False


def _from_single_file_compat(pipe_cls, ckpt_path: str, dtype: torch.dtype):
    sig = inspect.signature(pipe_cls.from_single_file).parameters
    init_sig = inspect.signature(pipe_cls.__init__).parameters
    kwargs: Dict[str, Any] = {}
    if "safety_checker" in init_sig:
        kwargs["safety_checker"] = None
    if "dtype" in sig:
        kwargs["dtype"] = dtype
    else:
        kwargs["torch_dtype"] = dtype
    try:
        return pipe_cls.from_single_file(ckpt_path, local_files_only=True, **kwargs)
    except Exception:
        return pipe_cls.from_single_file(ckpt_path, local_files_only=False, **kwargs)


def _cleanup_torch():
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        try:
            torch.cuda.ipc_collect()
        except Exception:
            pass


def _prepare_dimensions(width: int, height: int, input_image_path: Optional[str]) -> Tuple[int, int, Optional[Image.Image]]:
    ref_pil = None
    w, h = int(width), int(height)
    if input_image_path and os.path.isfile(input_image_path):
        ref_pil = Image.open(input_image_path).convert("RGB")
        target_area = min(max(w * h, 512 * 512), 1024 * 1024)
        orig_w, orig_h = ref_pil.size
        ratio = orig_w / orig_h if orig_h > 0 else 1.0
        w = max(64, round(math.sqrt(target_area * ratio) / 32) * 32)
        h = max(64, round(math.sqrt(target_area / ratio) / 32) * 32)
        while (w * h) > (1024 * 1024):
            if w >= h:
                w -= 32
            else:
                h -= 32
        w, h = max(64, w), max(64, h)
        ref_pil = ref_pil.resize((w, h), Image.Resampling.LANCZOS)
    else:
        w = max(64, (w // 16) * 16)
        h = max(64, (h // 16) * 16)
    return w, h, ref_pil


def _from_pretrained_compat(pipe_cls, source_path: str, dtype: torch.dtype, **extra):
    sig = inspect.signature(pipe_cls.from_pretrained).parameters
    kwargs = {"low_cpu_mem_usage": True, **extra}
    if "dtype" in sig:
        kwargs["dtype"] = dtype
    else:
        kwargs["torch_dtype"] = dtype
    return pipe_cls.from_pretrained(source_path, **kwargs)


_SAFETENSORS_DTYPE_MAP = {
    "BF16": torch.bfloat16,
    "F16": torch.float16,
    "F32": torch.float32,
    "F8_E4M3": getattr(torch, "float8_e4m3fn", torch.bfloat16),
    "I8": torch.int8,
    "I64": torch.int64,
    "I32": torch.int32,
    "U8": torch.uint8,
}


def _stream_safetensors_to_cuda_dict(ckpt_path: str) -> Dict[str, torch.Tensor]:
    """
    Legge un file .safetensors grande ordinato per byte offset sequenziali (16 MB buffer)
    e sposta ogni tensore direttamente su CUDA senza mmap globale su CPU/pagefile.
    """
    _ = torch.empty(1, device="cuda:0")
    sd: Dict[str, torch.Tensor] = {}
    with open(ckpt_path, "rb", buffering=16 * 1024 * 1024) as fp:
        hlen = struct.unpack("<Q", fp.read(8))[0]
        hdr = json.loads(fp.read(hlen).decode("utf-8"))
        base = 8 + hlen
        items = sorted(
            ((m["data_offsets"][0], m["data_offsets"][1], k, m) for k, m in hdr.items() if k != "__metadata__"),
            key=lambda x: x[0],
        )
        cur = base
        fp.seek(base)
        for s, e, k, m in items:
            if base + s != cur:
                fp.seek(base + s)
                cur = base + s
            sz = e - s
            buf = bytearray(sz)
            nread = fp.readinto(buf)
            cur += nread
            t = torch.frombuffer(buf, dtype=_SAFETENSORS_DTYPE_MAP[m["dtype"]]).reshape(m["shape"])
            sd[k] = t.to("cuda:0")
            del buf, t
    return sd


def _remap_qwen21_tr_key(key: str, tensor: torch.Tensor) -> List[Tuple[str, torch.Tensor]]:
    k = key.replace("model.diffusion_model.", "")
    if k.endswith("img_mlp.gate_up.weight"):
        gate, up = tensor.chunk(2, dim=0)
        return [
            (k.replace("gate_up", "gate_layer"), gate),
            (k.replace("gate_up", "proj"), up),
        ]
    return [(k, tensor)]


def _remap_qwen3vl_te_key(key: str, tensor: torch.Tensor) -> List[Tuple[str, torch.Tensor]]:
    if key.startswith(("model.embed_tokens.", "model.layers.", "model.norm.")):
        return [("model.language_model." + key[len("model."):], tensor)]
    return [(key, tensor)]


def _remap_strip_model_prefix(key: str, tensor: torch.Tensor) -> List[Tuple[str, torch.Tensor]]:
    if key.startswith("model."):
        return [(key[len("model."):], tensor)]
    return [(key, tensor)]


def _load_convrot_model_to_cuda(
    ckpt_path: Path,
    empty_model,
    target_dtype: torch.dtype,
    key_remap_fn=None,
):
    """
    Carica in modo sequenziale (zero mmap) un modello .safetensors (INT8 ConvRot o BF16/FP16)
    su VRAM CUDA dequantizzando/ruotando on-the-fly ogni layer in target_dtype.
    """
    from contextlib import nullcontext
    from accelerate.utils import set_module_tensor_to_device

    _ = torch.empty(1, device="cuda:0")
    dtype_code = {torch.float32: 0, torch.float16: 1, torch.bfloat16: 2}.get(target_dtype, 2)
    target_keys = set(empty_model.state_dict().keys())

    with open(ckpt_path, "rb", buffering=16 * 1024 * 1024) as fp:
        hlen = struct.unpack("<Q", fp.read(8))[0]
        hdr = json.loads(fp.read(hlen).decode("utf-8"))
        base = 8 + hlen

        items = sorted(
            ((m["data_offsets"][0], m["data_offsets"][1], k, m) for k, m in hdr.items() if k != "__metadata__"),
            key=lambda x: x[0],
        )

        quant_map: Dict[str, Dict[str, Any]] = {}
        scale_map: Dict[str, torch.Tensor] = {}
        main_items = []
        for s, e, k, m in items:
            if k.endswith(".comfy_quant") or k.endswith(".weight_scale"):
                fp.seek(base + s)
                raw = fp.read(e - s)
                if k.endswith(".comfy_quant"):
                    quant_map[k[: -len(".comfy_quant")]] = json.loads(raw.decode("utf-8"))
                else:
                    sc_t = torch.frombuffer(bytearray(raw), dtype=_SAFETENSORS_DTYPE_MAP[m["dtype"]]).reshape(m["shape"])
                    scale_map[k[: -len(".weight_scale")]] = sc_t.to("cuda:0")
            else:
                main_items.append((s, e, k, m))

        if quant_map:
            import comfy_kitchen as ck
            cap = torch.cuda.get_device_capability(0) if torch.cuda.is_available() else (0, 0)
            ck_ctx = ck.use_backend("cuda" if cap >= (7, 5) else "eager")
        else:
            ck_ctx = nullcontext()

        cur = -1
        with ck_ctx:
            for s, e, k, m in main_items:
                if base + s != cur:
                    fp.seek(base + s)
                    cur = base + s
                buf = bytearray(e - s)
                nread = fp.readinto(buf)
                cur += nread
                t = torch.frombuffer(buf, dtype=_SAFETENSORS_DTYPE_MAP[m["dtype"]]).reshape(m["shape"])

                if k.endswith(".weight") and k[: -len(".weight")] in quant_map:
                    prefix = k[: -len(".weight")]
                    cq = quant_map[prefix]
                    w_i8 = t.to("cuda:0")
                    sc = scale_map.pop(prefix)
                    if cq.get("convrot"):
                        gs = int(cq.get("convrot_groupsize", 256))
                        val = torch.ops.comfy_kitchen.dequantize_int8_convrot_weight_dtype(w_i8, sc, gs, dtype_code)
                    else:
                        val = torch.ops.comfy_kitchen.dequantize_int8_simple_dtype(w_i8, sc, dtype_code)
                    del w_i8, sc
                else:
                    val = t.to("cuda:0")
                del buf, t

                pairs = key_remap_fn(k, val) if key_remap_fn else [(k, val)]
                for tgt_k, tgt_v in pairs:
                    if tgt_k in target_keys:
                        set_module_tensor_to_device(empty_model, tgt_k, "cuda:0", value=tgt_v, dtype=target_dtype)
                del val, pairs

    for mod in empty_model.modules():
        for bname, buf in list(mod._buffers.items()):
            if buf is not None and buf.device.type == "cpu":
                mod._buffers[bname] = buf.to("cuda:0")

    empty_model.eval()
    _cleanup_torch()
    return empty_model


def _load_single_file_transformer_cuda(ckpt_path: Path, snapshot_dir: str, model_cls_name: str, dtype: torch.dtype):
    comp_cls = getattr(diffusers, model_cls_name, None)
    if comp_cls is None:
        return None
    if "convrot" in ckpt_path.name.lower():
        from accelerate import init_empty_weights
        sub_dir = Path(snapshot_dir) / "transformer"
        with init_empty_weights():
            cfg = comp_cls.load_config(str(sub_dir))
            model = comp_cls.from_config(cfg)
        remap = _remap_qwen21_tr_key if "QwenImage21" in model_cls_name else None
        return _load_convrot_model_to_cuda(ckpt_path, model, dtype, key_remap_fn=remap)
    if not hasattr(comp_cls, "from_single_file"):
        return None
    sd = _stream_safetensors_to_cuda_dict(str(ckpt_path))
    try:
        model = comp_cls.from_single_file(
            sd,
            config=snapshot_dir,
            subfolder="transformer",
            dtype=dtype,
            device="cuda",
            local_files_only=True,
        )
    finally:
        sd.clear()
        del sd
        _cleanup_torch()
    return model


def _load_component_direct_cuda(snapshot_dir: str, subfolder: str, model_cls_name: str, dtype: torch.dtype):
    """
    Carica i pesi safetensors di un modulo Diffusers direttamente nella VRAM CUDA
    tensore per tensore tramite safe_open(..., device='cuda:0'), azzerando l'uso di CPU RAM/mmap.
    """
    from accelerate import init_empty_weights
    from accelerate.utils import set_module_tensor_to_device

    comp_cls = getattr(diffusers, model_cls_name, None)
    if comp_cls is None:
        return None

    sub_dir = Path(snapshot_dir) / subfolder
    if not sub_dir.is_dir():
        return None

    index_file = sub_dir / "diffusion_pytorch_model.safetensors.index.json"
    single_file = sub_dir / "diffusion_pytorch_model.safetensors"

    if index_file.is_file():
        idx = json.loads(index_file.read_text(encoding="utf-8"))
        shard_files = [sub_dir / s for s in sorted(set(idx["weight_map"].values()))]
    elif single_file.is_file():
        shard_files = [single_file]
    else:
        return None

    with init_empty_weights():
        cfg = comp_cls.load_config(str(sub_dir))
        model = comp_cls.from_config(cfg)

    for shard_path in shard_files:
        sd = _stream_safetensors_to_cuda_dict(str(shard_path))
        try:
            for k, t in sd.items():
                set_module_tensor_to_device(model, k, "cuda:0", value=t, dtype=dtype)
        finally:
            sd.clear()
            del sd

    model.eval()
    return model


def _load_convrot_text_encoder(ckpt_path: Path, snapshot_dir: str, dtype: torch.dtype):
    import transformers
    from accelerate import init_empty_weights

    model_index_path = Path(snapshot_dir) / "model_index.json"
    model_index = json.loads(model_index_path.read_text(encoding="utf-8")) if model_index_path.is_file() else {}
    te_entry = model_index.get("text_encoder") or []
    te_cls_name = te_entry[1] if len(te_entry) == 2 else ""

    te_dir = Path(snapshot_dir) / "text_encoder"
    te_cfg = transformers.AutoConfig.from_pretrained(str(te_dir), local_files_only=True)
    with init_empty_weights():
        if te_cls_name == "Qwen3Model":
            te_model = transformers.Qwen3Model(te_cfg)
            remap = _remap_strip_model_prefix
        elif te_cls_name == "Qwen3ForCausalLM":
            te_model = transformers.Qwen3ForCausalLM(te_cfg)
            remap = None
        else:
            te_model = transformers.Qwen3VLForConditionalGeneration(te_cfg)
            remap = _remap_qwen3vl_te_key
    return _load_convrot_model_to_cuda(ckpt_path, te_model, dtype, key_remap_fn=remap)


def _to_device_tree(val, device: str):
    if isinstance(val, list):
        return [_to_device_tree(x, device) for x in val]
    if isinstance(val, tuple):
        return tuple(_to_device_tree(x, device) for x in val)
    if isinstance(val, torch.Tensor):
        return val.to(device)
    return val


def _apply_sd_quality_defaults(pipe, compute_dtype: torch.dtype, has_cuda: bool, is_turbo: bool = False):
    if not is_turbo:
        try:
            pipe.scheduler = diffusers.DPMSolverMultistepScheduler.from_config(
                pipe.scheduler.config,
                use_karras_sigmas=True,
                algorithm_type="dpmsolver++",
            )
        except Exception:
            pass
    if has_cuda and hasattr(pipe, "vae") and pipe.vae is not None and compute_dtype == torch.float16:
        pipe.vae.to(dtype=torch.float32)
        orig_encode = pipe.vae.encode
        orig_decode = pipe.vae.decode

        def _safe_fp32_encode(x, *args, **kwargs):
            out = orig_encode(x.to(dtype=torch.float32), *args, **kwargs)
            if hasattr(out, "latent_dist") and hasattr(out.latent_dist, "parameters"):
                d_cls = type(out.latent_dist)
                out.latent_dist = d_cls(out.latent_dist.parameters.to(dtype=compute_dtype))
            return out

        def _safe_fp32_decode(z, *args, **kwargs):
            return orig_decode(z.to(dtype=torch.float32), *args, **kwargs)

        pipe.vae.encode = _safe_fp32_encode
        pipe.vae.decode = _safe_fp32_decode


def _get_bnb_4bit_config(compute_dtype: torch.dtype):
    try:
        from diffusers import BitsAndBytesConfig as DiffusersBnBConfig
        return DiffusersBnBConfig(load_in_4bit=True, bnb_4bit_compute_dtype=compute_dtype, bnb_4bit_quant_type="nf4")
    except Exception:
        return None


def _load_and_encode_sequential(
    pipe_cls,
    source_path: str,
    compute_dtype: torch.dtype,
    prompt: str,
    negative_prompt: str,
    ref_pil: Optional[Image.Image],
    use_true_cfg: bool,
    cfg: float,
    supports_edit: bool,
    repo_id: str,
    local_te_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Fase 1: carica solo il Text Encoder su GPU, calcola gli embeddings e termina."""
    te_dir_healthy = is_hf_snapshot_healthy(Path(source_path), require_transformer=False, require_text_encoder=True, require_vae=False)
    total_vram_gb = (torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)) if torch.cuda.is_available() else 0.0
    if (not te_dir_healthy) and local_te_path is not None:
        emit("status", phase="loading_encoder", message=f"Caricamento Text Encoder locale {local_te_path.name} in VRAM...")
        te_obj = _load_convrot_text_encoder(local_te_path, source_path, compute_dtype)
        enc_pipe = _from_pretrained_compat(
            pipe_cls,
            source_path,
            compute_dtype,
            text_encoder=te_obj,
            transformer=None,
            vae=None,
            local_files_only=True,
        )
        te_obj = None
    else:
        emit("status", phase="loading_encoder", message=f"Caricamento Text Encoder ({repo_id})...")
        enc_kw_load: Dict[str, Any] = {
            "transformer": None,
            "vae": None,
            "device_map": "auto" if total_vram_gb < 20.0 else "cuda",
            "local_files_only": True,
        }
        if 0 < total_vram_gb < 18.0:
            bnb_cfg = _get_bnb_4bit_config(compute_dtype)
            if bnb_cfg is not None:
                enc_kw_load["quantization_config"] = bnb_cfg
        enc_pipe = _from_pretrained_compat(pipe_cls, source_path, compute_dtype, **enc_kw_load)

    eff_prompt = prompt
    cond_imgs = None
    if ref_pil is not None and supports_edit:
        if "qwen" in repo_id.lower():
            rgba_ref = ref_pil.convert("RGBA")
            cond_imgs = [rgba_ref]
            if "<image1>" not in eff_prompt:
                eff_prompt = f"Modify <image1>: {eff_prompt}"
        else:
            cond_imgs = ref_pil

    enc_sig = inspect.signature(enc_pipe.encode_prompt).parameters
    enc_kw: Dict[str, Any] = {"prompt": eff_prompt, "device": torch.device("cuda")}
    if cond_imgs is not None and "image" in enc_sig:
        enc_kw["image"] = cond_imgs
    if "do_classifier_free_guidance" in enc_sig:
        do_cfg = float(cfg) > 1.0
        enc_kw["do_classifier_free_guidance"] = do_cfg
        if do_cfg and "negative_prompt" in enc_sig:
            enc_kw["negative_prompt"] = negative_prompt if negative_prompt else ""

    with torch.no_grad():
        pos_out = enc_pipe.encode_prompt(**enc_kw)

    neg_out = None
    if use_true_cfg and float(cfg) > 1.0:
        neg_kw = dict(enc_kw)
        neg_kw["prompt"] = negative_prompt if negative_prompt else " "
        with torch.no_grad():
            neg_out = enc_pipe.encode_prompt(**neg_kw)
    elif (not use_true_cfg) and ("do_classifier_free_guidance" in enc_sig) and isinstance(pos_out, tuple) and len(pos_out) == 2 and float(cfg) > 1.0:
        pos_only, neg_only = pos_out
        pos_out = (pos_only,)
        neg_out = (neg_only,)

    def _to_cpu(val):
        if isinstance(val, (tuple, list)):
            return type(val)(_to_cpu(x) for x in val)
        if isinstance(val, torch.Tensor):
            return val.detach().cpu()
        return val

    res = {
        "pos": _to_cpu(pos_out),
        "neg": _to_cpu(neg_out) if neg_out is not None else None,
        "cond_imgs": cond_imgs,
    }

    del enc_pipe, pos_out, neg_out
    _cleanup_torch()
    return res


def _encode_via_clean_subprocess(
    model_name: str,
    prompt: str,
    negative_prompt: str,
    width: int,
    height: int,
    cfg: float,
    input_image_path: Optional[str],
    snapshot_dir: str,
) -> Dict[str, Any]:
    """Esegue Fase 1 in un subprocesso effimero così Windows rilascia il 100% di RAM/VRAM."""
    fd, tmp_pt = tempfile.mkstemp(prefix="omni_enc_", suffix=".pt")
    os.close(fd)
    try:
        cmd = [
            sys.executable,
            "-u",
            os.path.abspath(__file__),
            "--model", model_name,
            "--prompt", prompt,
            "--negative-prompt", negative_prompt or "",
            "--width", str(width),
            "--height", str(height),
            "--cfg", str(cfg),
            "--output", tmp_pt,
            "--models-dir", snapshot_dir,
            "--stage-encode-out", tmp_pt,
        ]
        if input_image_path and os.path.isfile(input_image_path):
            cmd.extend(["--input-image", input_image_path])

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in proc.stdout:
            line_s = line.strip()
            if line_s.startswith("__EVENT__"):
                print(line_s, flush=True)
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"Subprocesso encoding terminato con codice {ret}")
        return torch.load(tmp_pt, map_location="cpu", weights_only=False)
    finally:
        try:
            os.remove(tmp_pt)
        except Exception:
            pass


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
    models_dir: str = None,
    lora_path: str = None,
    lora_scale: float = 1.0,
):
    spec = _resolve_model_spec(model_name, models_dir=models_dir)
    repo_id = spec["repo_id"]
    w, h, ref_pil = _prepare_dimensions(width, height, input_image_path)

    has_cuda = torch.cuda.is_available()
    total_vram_gb = (torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)) if has_cuda else 0.0
    prefer_fp16 = bool(spec.get("prefer_fp16"))
    if has_cuda:
        compute_dtype = torch.float16 if prefer_fp16 else torch.bfloat16
    elif sys.platform == "darwin" and getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        compute_dtype = torch.float16
    else:
        compute_dtype = torch.float32

    local_single_ckpt: Optional[Path] = None
    if spec.get("resolved_single_file") and os.path.isfile(spec["resolved_single_file"]):
        local_single_ckpt = Path(spec["resolved_single_file"])
    elif spec.get("single_file") and spec.get("local_filenames"):
        local_single_ckpt = find_local_checkpoint(spec["local_filenames"], _collect_model_search_dirs(models_dir))

    encoded_cache = None
    pipe = None

    if local_single_ckpt is not None:
        base_pipe_name = spec.get("pipeline_cls") or "StableDiffusionPipeline"
        if "XL" in base_pipe_name:
            pipe_cls = diffusers.StableDiffusionXLImg2ImgPipeline if ref_pil is not None else diffusers.StableDiffusionXLPipeline
        else:
            pipe_cls = diffusers.StableDiffusionImg2ImgPipeline if ref_pil is not None else diffusers.StableDiffusionPipeline
        call_sig = inspect.signature(pipe_cls.__call__).parameters
        emit("status", phase="init", message=f"Caricamento {local_single_ckpt.name} (Diffusers CUDA)...")
        pipe = _from_single_file_compat(pipe_cls, str(local_single_ckpt), compute_dtype)
        if has_cuda and total_vram_gb < 10.0 and hasattr(pipe, "enable_model_cpu_offload"):
            pipe.enable_model_cpu_offload()
        elif has_cuda:
            pipe.to("cuda")
        elif compute_dtype == torch.float16:
            pipe.to("mps")
        _apply_sd_quality_defaults(pipe, compute_dtype, has_cuda, is_turbo=bool(spec.get("is_turbo")))
        if not negative_prompt and not spec.get("is_turbo"):
            negative_prompt = (
                "lowres, bad anatomy, bad hands, blurry, ugly, tiling, watermark, "
                "signature, deformed, mutated, oversaturated, plastic skin, artifacts"
            )
    else:
        snapshot_dir, was_cached = _ensure_local_snapshot(repo_id, models_dir=models_dir, spec=spec)

        if was_cached:
            emit("status", phase="init", message=f"Caricamento {repo_id} dalla cache locale (Diffusers standalone)...")

        pipe_cls = getattr(diffusers, spec.get("pipeline_cls") or "", None) or diffusers.DiffusionPipeline
        if ref_pil is not None and spec.get("pipeline_cls") == "StableDiffusionPipeline":
            pipe_cls = diffusers.StableDiffusionImg2ImgPipeline
        elif ref_pil is not None and spec.get("pipeline_cls") == "StableDiffusionXLPipeline":
            pipe_cls = diffusers.StableDiffusionXLImg2ImgPipeline

        call_sig = inspect.signature(pipe_cls.__call__).parameters
        can_sequential = (
            has_cuda
            and "prompt_embeds" in call_sig
            and hasattr(pipe_cls, "encode_prompt")
            and "unet" not in inspect.signature(pipe_cls.__init__).parameters
        )

        if can_sequential:
            encoded_cache = _encode_via_clean_subprocess(
                model_name=model_name,
                prompt=prompt,
                negative_prompt=negative_prompt,
                width=w,
                height=h,
                cfg=cfg,
                input_image_path=input_image_path,
                snapshot_dir=snapshot_dir,
            )

            emit("status", phase="loading_model", message=f"Caricamento Transformer e VAE ({repo_id})...")
            model_index_path = Path(snapshot_dir) / "model_index.json"
            model_index = json.loads(model_index_path.read_text(encoding="utf-8")) if model_index_path.is_file() else {}

            load_kw: Dict[str, Any] = {
                "text_encoder": None,
                "local_files_only": True,
            }

            use_low_vram_4bit = (total_vram_gb > 0) and (total_vram_gb < 18.0)
            tr_entry = model_index.get("transformer")
            if isinstance(tr_entry, list) and len(tr_entry) == 2 and tr_entry[0] == "diffusers":
                tr_hf_ok = is_hf_snapshot_healthy(Path(snapshot_dir), require_transformer=True, require_text_encoder=False, require_vae=False)
                tr_obj = None
                if tr_hf_ok and not use_low_vram_4bit:
                    tr_obj = _load_component_direct_cuda(snapshot_dir, "transformer", tr_entry[1], compute_dtype)
                elif not tr_hf_ok:
                    local_tr = _find_local_transformer_ckpt(spec, models_dir=models_dir)
                    if local_tr is not None:
                        emit("status", phase="loading_model", message=f"Streaming {local_tr.name} direttamente in VRAM...")
                        tr_obj = _load_single_file_transformer_cuda(local_tr, snapshot_dir, tr_entry[1], compute_dtype)
                if tr_obj is not None:
                    load_kw["transformer"] = tr_obj

            vae_entry = model_index.get("vae")
            if isinstance(vae_entry, list) and len(vae_entry) == 2 and vae_entry[0] == "diffusers":
                vae_dtype = torch.float32 if has_cuda else compute_dtype
                vae_hf_ok = is_hf_snapshot_healthy(Path(snapshot_dir), require_transformer=False, require_text_encoder=False, require_vae=True)
                vae_obj = _load_component_direct_cuda(snapshot_dir, "vae", vae_entry[1], vae_dtype) if vae_hf_ok else None
                if vae_obj is None:
                    local_vae = _find_local_vae_ckpt(spec, models_dir=models_dir)
                    if local_vae is not None and vae_entry[1] == "AutoencoderKL":
                        vae_obj = diffusers.AutoencoderKL.from_single_file(
                            str(local_vae), config=snapshot_dir, subfolder="vae", dtype=vae_dtype, local_files_only=True
                        ).to("cuda")
                if vae_obj is not None:
                    load_kw["vae"] = vae_obj

            if "transformer" not in load_kw or "vae" not in load_kw:
                if use_low_vram_4bit:
                    bnb_cfg = _get_bnb_4bit_config(compute_dtype)
                    if bnb_cfg is not None:
                        load_kw["quantization_config"] = bnb_cfg
                    load_kw["device_map"] = "auto"
                else:
                    load_kw["device_map"] = "cuda"

            pipe = _from_pretrained_compat(pipe_cls, snapshot_dir, compute_dtype, **load_kw)
            if use_low_vram_4bit and "device_map" not in load_kw and hasattr(pipe, "enable_model_cpu_offload"):
                pipe.enable_model_cpu_offload()
            load_kw.pop("transformer", None)
            load_kw.pop("vae", None)
            tr_obj = None
            vae_obj = None
        else:
            emit("status", phase="loading_model", message=f"Caricamento {repo_id}...")
            extra_kw: Dict[str, Any] = {"local_files_only": True}
            if has_cuda and "transformer" in inspect.signature(pipe_cls.__init__).parameters:
                extra_kw["device_map"] = "auto" if total_vram_gb < 18.0 else "cuda"
            pipe = _from_pretrained_compat(pipe_cls, snapshot_dir, compute_dtype, **extra_kw)
            if has_cuda and total_vram_gb < 10.0 and hasattr(pipe, "enable_model_cpu_offload"):
                pipe.enable_model_cpu_offload()
            elif has_cuda and "device_map" not in extra_kw:
                pipe.to("cuda")
            elif not has_cuda and compute_dtype == torch.float16:
                pipe.to("mps")
            if prefer_fp16:
                _apply_sd_quality_defaults(pipe, compute_dtype, has_cuda, is_turbo=bool(spec.get("is_turbo")))
                if not negative_prompt and not spec.get("is_turbo"):
                    negative_prompt = (
                        "lowres, bad anatomy, bad hands, blurry, ugly, tiling, watermark, "
                        "signature, deformed, mutated, oversaturated, plastic skin, artifacts"
                    )

    if lora_path and os.path.isfile(lora_path) and hasattr(pipe, "load_lora_weights"):
        emit("status", phase="loading_model", message=f"Caricamento LoRA {os.path.basename(lora_path)}...")
        pipe.load_lora_weights(lora_path)
        if hasattr(pipe, "fuse_lora"):
            pipe.fuse_lora(lora_scale=float(lora_scale))

    if hasattr(pipe, "vae") and pipe.vae is not None:
        if hasattr(pipe.vae, "enable_slicing"):
            pipe.vae.enable_slicing()
        total_vram_gb = (torch.cuda.get_device_properties(0).total_memory / (1024 ** 3)) if has_cuda else 0.0
        if hasattr(pipe.vae, "enable_tiling") and (not has_cuda or total_vram_gb < 12.0 or (w * h) > (1536 * 1536)):
            pipe.vae.enable_tiling()
        if has_cuda:
            orig_vae_decode = pipe.vae.decode
            vae_param_dtype = next(pipe.vae.parameters()).dtype

            def _decode_safe(*d_args, **d_kwargs):
                if getattr(pipe, "transformer", None) is not None:
                    pipe.transformer = None
                    _cleanup_torch()
                if d_args and isinstance(d_args[0], torch.Tensor) and d_args[0].dtype != vae_param_dtype:
                    d_args = (d_args[0].to(dtype=vae_param_dtype),) + d_args[1:]
                elif "z" in d_kwargs and isinstance(d_kwargs["z"], torch.Tensor) and d_kwargs["z"].dtype != vae_param_dtype:
                    d_kwargs = dict(d_kwargs)
                    d_kwargs["z"] = d_kwargs["z"].to(dtype=vae_param_dtype)
                return orig_vae_decode(*d_args, **d_kwargs)

            pipe.vae.decode = _decode_safe

            if hasattr(pipe.vae, "encode"):
                orig_vae_encode = pipe.vae.encode

                def _encode_safe(*e_args, **e_kwargs):
                    if e_args and isinstance(e_args[0], torch.Tensor) and e_args[0].dtype != vae_param_dtype:
                        e_args = (e_args[0].to(dtype=vae_param_dtype),) + e_args[1:]
                    return orig_vae_encode(*e_args, **e_kwargs)

                pipe.vae.encode = _encode_safe

    gen_device = "cuda" if has_cuda else "cpu"
    generator = torch.Generator(device=gen_device).manual_seed(int(seed))

    call_kwargs: Dict[str, Any] = {
        "num_inference_steps": int(steps),
        "generator": generator,
    }
    if "width" in call_sig:
        call_kwargs["width"] = w
    if "height" in call_sig:
        call_kwargs["height"] = h

    if encoded_cache is not None:
        pos = encoded_cache["pos"]
        pos_embeds = _to_device_tree(pos[0], "cuda")
        pos_mask = _to_device_tree(pos[1], "cuda") if len(pos) > 1 and pos[1] is not None else None
        pos_img_pad = _to_device_tree(pos[2], "cuda") if len(pos) > 2 and pos[2] is not None else None

        call_kwargs["prompt"] = None
        call_kwargs["prompt_embeds"] = pos_embeds
        if pos_mask is not None and "prompt_embeds_mask" in call_sig:
            call_kwargs["prompt_embeds_mask"] = pos_mask

        if encoded_cache["cond_imgs"] is not None and "image" in call_sig:
            call_kwargs["image"] = encoded_cache["cond_imgs"]
            if "strength" in call_sig and denoise < 1.0:
                call_kwargs["strength"] = float(denoise)

        if pos_img_pad is not None:
            neg_img_pad = (
                _to_device_tree(encoded_cache["neg"][2], "cuda")
                if encoded_cache.get("neg") and len(encoded_cache["neg"]) > 2 and encoded_cache["neg"][2] is not None
                else None
            )
            call_idx = {"n": 0}

            def _cached_encode_prompt(*args, **kwargs):
                call_idx["n"] += 1
                if call_idx["n"] == 1:
                    return pos_embeds, pos_mask, pos_img_pad
                neg_t = encoded_cache["neg"]
                return _to_device_tree(neg_t[0], "cuda"), (_to_device_tree(neg_t[1], "cuda") if neg_t[1] is not None else None), neg_img_pad

            pipe.encode_prompt = _cached_encode_prompt

        if spec.get("uses_true_cfg") and "true_cfg_scale" in call_sig:
            call_kwargs["true_cfg_scale"] = float(cfg)
            if encoded_cache.get("neg") is not None:
                neg = encoded_cache["neg"]
                call_kwargs["negative_prompt"] = None
                call_kwargs["negative_prompt_embeds"] = _to_device_tree(neg[0], "cuda")
                if len(neg) > 1 and neg[1] is not None and "negative_prompt_embeds_mask" in call_sig:
                    call_kwargs["negative_prompt_embeds_mask"] = _to_device_tree(neg[1], "cuda")
        else:
            if "guidance_scale" in call_sig:
                call_kwargs["guidance_scale"] = float(cfg)
            if encoded_cache.get("neg") is not None and "negative_prompt_embeds" in call_sig:
                call_kwargs["negative_prompt"] = None
                call_kwargs["negative_prompt_embeds"] = _to_device_tree(encoded_cache["neg"][0], "cuda")
    else:
        call_kwargs["prompt"] = prompt
        if ref_pil is not None and "image" in call_sig and spec.get("supports_edit", True):
            if "qwen" in repo_id.lower():
                call_kwargs["image"] = [ref_pil.convert("RGBA")]
                if "<image1>" not in prompt:
                    call_kwargs["prompt"] = f"Modify <image1>: {prompt}"
            else:
                call_kwargs["image"] = ref_pil
            if "strength" in call_sig and denoise < 1.0:
                call_kwargs["strength"] = float(denoise)

        if spec.get("uses_true_cfg") and "true_cfg_scale" in call_sig:
            call_kwargs["true_cfg_scale"] = float(cfg)
            if "negative_prompt" in call_sig and float(cfg) > 1.0:
                call_kwargs["negative_prompt"] = negative_prompt if negative_prompt else " "
        else:
            if "guidance_scale" in call_sig:
                call_kwargs["guidance_scale"] = float(cfg)
            if "negative_prompt" in call_sig and negative_prompt:
                call_kwargs["negative_prompt"] = negative_prompt

    last_t = time.time()

    def step_callback(_pipe, step_index, _timestep, callback_kwargs):
        nonlocal last_t
        now = time.time()
        step_dt = round(now - last_t, 2)
        last_t = now
        tot = max(1, int(steps))
        cur_step = min(tot, step_index + 1)
        pct = min(100, int((cur_step / tot) * 100))
        rem = max(0, tot - cur_step)
        eta = round(rem * step_dt, 1) if cur_step > 0 else None
        emit("progress", step=cur_step, total_steps=tot, pct=pct, step_time=step_dt, eta_seconds=eta)
        return callback_kwargs

    if "callback_on_step_end" in call_sig:
        call_kwargs["callback_on_step_end"] = step_callback

    gpu_label = torch.cuda.get_device_name(0) if has_cuda else "CPU"
    emit("status", phase="sampling_started", message=f"Avvio denoising su {gpu_label} (passi: {steps})...")

    t0 = time.time()
    result = pipe(**call_kwargs)
    total_duration = round(time.time() - t0, 1)

    image = result.images[0]
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    image.save(output_path)

    try:
        del result, pipe, generator, encoded_cache
    except Exception:
        pass
    _cleanup_torch()

    emit(
        "done",
        output_path=output_path,
        width=image.width,
        height=image.height,
        steps=steps,
        sample_seconds=total_duration,
        decode_seconds=0.0,
        total_seconds=total_duration,
    )


run_qwen_image_21 = run_diffusion_engine


def _composite_inpaint(original_path: Optional[str], mask_path: Optional[str], output_path: str) -> None:
    """Fase 5.3: inpainting — ricompone l'immagine originale con il risultato
    generato SOLO dove la maschera e' chiara (bianco = rigenera).
    Se l'originale non esiste, il risultato resta invariato."""
    if not original_path or not os.path.isfile(original_path) or not mask_path or not os.path.isfile(mask_path):
        return
    orig = Image.open(original_path).convert("RGB")
    mask = Image.open(mask_path).convert("L")
    if mask.size != orig.size:
        mask = mask.resize(orig.size, Image.Resampling.LANCZOS)
    gen = Image.open(output_path).convert("RGB")
    if gen.size != orig.size:
        gen = gen.resize(orig.size, Image.Resampling.LANCZOS)
    # Image.composite: pixel dove la maschera e' bianca vengono dal generato
    composited = Image.composite(gen, orig, mask)
    composited.save(output_path)


def main():
    parser = argparse.ArgumentParser(description="OmniLocal AI Standalone Diffusers Engine (PyTorch CUDA)")
    parser.add_argument("--model", type=str, default="Qwen-Image-2.1", help="Model ID")
    parser.add_argument("--prompt", type=str, required=True, help="Positive prompt text")
    parser.add_argument("--negative-prompt", type=str, default="", help="Negative prompt text")
    parser.add_argument("--width", type=int, default=1024, help="Image width")
    parser.add_argument("--height", type=int, default=1024, help="Image height")
    parser.add_argument("--steps", type=int, default=20, help="Number of sampling steps")
    parser.add_argument("--cfg", type=float, default=4.0, help="CFG / True CFG scale")
    parser.add_argument("--seed", type=int, default=42, help="Seed")
    parser.add_argument("--output", type=str, required=True, help="Destination PNG file path")
    parser.add_argument("--input-image", type=str, default=None, help="Reference input image path for editing")
    parser.add_argument("--mask", type=str, default=None, help="Inpainting mask (white = region to regenerate)")
    parser.add_argument("--denoise", type=float, default=1.0, help="Denoising strength (0.0 to 1.0)")
    parser.add_argument("--models-dir", type=str, default=None, help="Custom models / HF hub root directory")
    parser.add_argument("--lora", type=str, default=None, help="Optional LoRA .safetensors file path")
    parser.add_argument("--lora-scale", type=float, default=1.0, help="LoRA adapter scale")
    parser.add_argument("--stage-encode-out", type=str, default=None, help="Internal: run text encoding only and save .pt")

    args = parser.parse_args()

    try:
        if args.stage_encode_out:
            spec = _resolve_model_spec(args.model, models_dir=args.models_dir)
            repo_id = spec["repo_id"]
            snap = args.models_dir if (args.models_dir and os.path.isfile(os.path.join(args.models_dir, "model_index.json"))) else _find_complete_hf_snapshot(repo_id, models_dir=args.models_dir, spec=spec)
            if not snap:
                raise FileNotFoundError(f"Snapshot completo non trovato per {repo_id}")
            w, h, ref_pil = _prepare_dimensions(args.width, args.height, args.input_image)
            compute_dtype = torch.bfloat16 if torch.cuda.is_available() else torch.float32
            pipe_cls = getattr(diffusers, spec["pipeline_cls"], None) or diffusers.DiffusionPipeline
            enc_res = _load_and_encode_sequential(
                pipe_cls=pipe_cls,
                source_path=snap,
                compute_dtype=compute_dtype,
                prompt=args.prompt,
                negative_prompt=args.negative_prompt,
                ref_pil=ref_pil,
                use_true_cfg=spec.get("uses_true_cfg", False),
                cfg=args.cfg,
                supports_edit=spec.get("supports_edit", True),
                repo_id=repo_id,
                local_te_path=_find_local_text_encoder_ckpt(spec, models_dir=args.models_dir),
            )
            torch.save(enc_res, args.stage_encode_out)
            sys.exit(0)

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
            models_dir=args.models_dir,
            lora_path=args.lora,
            lora_scale=args.lora_scale,
        )
        if args.mask:
            _composite_inpaint(args.input_image, args.mask, args.output)
    except Exception as e:
        import traceback
        emit("error", error=f"{str(e)}\n{traceback.format_exc()}")
        sys.exit(1)


if __name__ == "__main__":
    main()
