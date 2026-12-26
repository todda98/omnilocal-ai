"""
OmniLocal AI - Hugging Face Hub Live Search & Hardware Fit Recommender
Cerca i modelli piu scaricati del momento (GGUF per chat e Diffusers per immagini)
e calcola la compatibilita reale con la GPU/RAM dell'host o del dispositivo.
"""

import logging
import math
import os
import re
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("omnilocal.model_hub")

HF_MODELS_API = "https://huggingface.co/api/models"

_QUANT_MULTIPLIERS = [
    ("iq1", 0.22),
    ("iq2", 0.30),
    ("q2_k", 0.36),
    ("iq3", 0.42),
    ("q3_k", 0.48),
    ("iq4", 0.54),
    ("q4_0", 0.56),
    ("q4_k_s", 0.57),
    ("q4_k_m", 0.62),
    ("q4_k_xl", 0.65),
    ("q5_k_s", 0.68),
    ("q5_k_m", 0.72),
    ("q6_k", 0.84),
    ("q8_0", 1.08),
    ("f16", 2.05),
    ("fp16", 2.05),
    ("bf16", 2.05),
]

_PREFERRED_GGUF_QUANTS = [
    "q4_k_m",
    "ud-q4_k_xl",
    "q4_k_s",
    "q4_0",
    "iq4_xs",
    "q5_k_m",
    "q6_k",
    "q8_0",
]


def _parse_params_billions(repo_id: str, params_total: Optional[int]) -> Optional[float]:
    if params_total and params_total > 100_000_000:
        return round(params_total / 1_000_000_000, 2)
    m = re.search(r"(?:^|[-_/])(\d+(?:\.\d+)?)\s*[bB](?:$|[-_/.])", repo_id)
    if m:
        try:
            return float(m.group(1))
        except Exception:
            pass
    return None


def _collect_gguf_variants(siblings: List[Dict[str, Any]]) -> Dict[str, Any]:
    gguf_files = [
        str(s.get("rfilename") or "")
        for s in (siblings or [])
        if str(s.get("rfilename") or "").lower().endswith(".gguf")
    ]
    mmproj_files = sorted(f for f in gguf_files if "mmproj" in f.lower())
    #Preferisci BF16/F16 mmproj se disponibile
    best_mmproj = next((f for f in mmproj_files if "bf16" in f.lower() or "f16" in f.lower()), mmproj_files[0] if mmproj_files else None)
    aux_files = [
        f for f in gguf_files
        if "repair-lora" in f.lower()
        or "-ngram-" in f.lower()
        or re.search(r"[-_.]lora\.gguf$", f.lower())
    ]

    primary_pool = [
        f for f in gguf_files
        if "mmproj" not in f.lower()
        and "imatrix" not in f.lower()
        and f not in aux_files
    ]
    singles = [f for f in primary_pool if not re.search(r"-\d{5}-of-\d{5}\.gguf$", f.lower())]
    first_shards = [f for f in primary_pool if re.search(r"-00001-of-\d{5}\.gguf$", f.lower())]
    candidates = (singles + first_shards) or primary_pool

    def _quant_rank(fname: str) -> int:
        low = fname.lower()
        for idx, q in enumerate(_PREFERRED_GGUF_QUANTS):
            if q in low:
                return idx
        return len(_PREFERRED_GGUF_QUANTS) + 1

    ordered = sorted(dict.fromkeys(candidates), key=_quant_rank)
    return {
        "best_file": ordered[0] if ordered else None,
        "available_files": ordered[:14],
        "mmproj_file": best_mmproj,
        "aux_files": aux_files[:4],
    }


_QUANT_DESCRIPTIONS = [
    ("ad-iq4_xs", "AD-IQ4_XS", "Alta / Consigliata", "4.25 bpw Adaptive + imatrix • Ideale per Qwen4 su GPU 32 GB con contesto 32K"),
    ("ad-q4_k_m", "AD-Q4_K_M", "Alta", "4.85 bpw Adaptive K-Quant • Ottima fedeltà su GPU 32–48 GB"),
    ("ad-q5_k_m", "AD-Q5_K_M", "Molto Alta", "5.7 bpw Adaptive • Precisione elevata (richiede ~30+ GB VRAM o offload)"),
    ("ad-q6_k", "AD-Q6_K", "Quasi Lossless", "6.6 bpw Adaptive • Massima fedeltà vicino a FP16"),
    ("ad-iq3_s", "AD-IQ3_S", "Compatta", "3.4 bpw Adaptive I-Quant • Per GPU 20–24 GB"),
    ("ad-iq2_xs", "AD-IQ2_XS", "Ultra Compatta", "2.3 bpw Adaptive • Entra in ~16 GB VRAM con compromesso su dettagli fini"),
    ("ad-iq2_xxs", "AD-IQ2_XXS", "Estrema", "2.06 bpw Adaptive • Minimo ingombro VRAM"),
    ("ud-q4_k_xl", "UD-Q4_K_XL", "Alta (Dynamic 2.0)", "Unsloth Dynamic 2.0 • Pesi sensibili a precisione più alta, ottimo equilibrio"),
    ("ud-q5_k_xl", "UD-Q5_K_XL", "Molto Alta (Dynamic)", "Unsloth Dynamic 2.0 5-bit • Fedeltà superiore su codice e ragionamento"),
    ("ud-q6_k_xl", "UD-Q6_K_XL", "Quasi Lossless", "Unsloth Dynamic 2.0 6-bit • Vicino a BF16"),
    ("ud-iq2_xxs", "UD-IQ2_XXS", "Estrema (Dynamic)", "Unsloth Dynamic 2-bit • Pensata per hardware con poca VRAM"),
    ("iq4_xs", "IQ4_XS", "Alta / Compatta", "4.25 bpw I-Quant • Qualità simile a Q4_K_M ma ~15% più leggera"),
    ("iq4_nl", "IQ4_NL", "Alta", "4.5 bpw Non-Linear I-Quant • Buon compromesso qualità/VRAM"),
    ("q4_k_m", "Q4_K_M", "Bilanciata (Standard)", "4.85 bpw K-Quant • Lo standard di riferimento per velocità e qualità"),
    ("q4_k_s", "Q4_K_S", "Bilanciata", "4.58 bpw K-Quant Small • Leggermente più compatta di Q4_K_M"),
    ("q4_0", "Q4_0", "Legacy 4-bit", "4.5 bpw classico • Molto veloce, un po' meno accurato di K/IQ"),
    ("q5_k_m", "Q5_K_M", "Molto Alta", "5.67 bpw K-Quant • Ottima per coding complesso e ragionamento"),
    ("q5_k_s", "Q5_K_S", "Alta", "5.54 bpw K-Quant • Buon compromesso prima di Q6_K"),
    ("q6_k", "Q6_K", "Quasi Lossless", "6.57 bpw • Quasi indistinguibile da FP16"),
    ("q8_0", "Q8_0", "Massima (8-bit)", "8.5 bpw • Riferimento quasi senza perdita, richiede più VRAM"),
    ("iq3_xs", "IQ3_XS", "Compatta", "3.3 bpw I-Quant • Riduce la VRAM mantenendo buona coerenza"),
    ("iq3_s", "IQ3_S", "Compatta", "3.4 bpw I-Quant • Riduce la VRAM rispetto a 4-bit"),
    ("q3_k_m", "Q3_K_M", "Compatta", "3.9 bpw K-Quant • Buon compromesso medio su GPU da 16–24 GB"),
    ("q2_k", "Q2_K", "Ultra Compatta", "3.3 bpw K-Quant • Uso su VRAM molto stretta"),
    ("bf16", "BF16", "Full Precision", "16-bit Brain Float • Nessuna quantizzazione, solo GPU high-VRAM/CPU"),
    ("f16", "F16", "Full Precision", "16-bit Float • Nessuna quantizzazione"),
]


def _describe_quant(filename: str) -> Dict[str, str]:
    low = (filename or "").lower()
    for key, label, quality, note in _QUANT_DESCRIPTIONS:
        if key in low:
            return {"quant": label, "quality": quality, "note": note}
    m = re.search(r"-((?:ud-|ad-)?(?:iq\d+_[a-z]+|q\d+_[a-z0-9_]+|bf16|f16))(?:-00001-of-\d+|\.gguf$)", low)
    if m:
        lbl = m.group(1).upper()
        return {"quant": lbl, "quality": "Standard", "note": f"Quantizzazione {lbl}"}
    return {"quant": "GGUF", "quality": "Standard", "note": "File modello GGUF"}


def list_hf_repo_files(repo_id: str, revision: str = "main", hw_capacity_gb: float = 32.0) -> Dict[str, Any]:
    """Elenca i file GGUF (quant, VRAM stimata, descrizione, mmproj, Repair-LoRA) di un repository HF."""
    clean_repo = (repo_id or "").strip().strip("/")
    if not clean_repo or "/" not in clean_repo or ".." in clean_repo:
        raise ValueError("Repo ID non valido (formato atteso: autore/modello)")
    clean_rev = (revision or "main").strip() or "main"
    url = f"{HF_MODELS_API}/{clean_repo}/tree/{clean_rev}"
    with httpx.Client(timeout=12.0, follow_redirects=True) as client:
        resp = client.get(url, headers={"User-Agent": "OmniLocal-AI/2.0"})
        resp.raise_for_status()
        items = resp.json()

    siblings = []
    size_map: Dict[str, int] = {}
    for entry in items or []:
        if entry.get("type") != "file":
            continue
        p = str(entry.get("path") or "")
        if p.lower().endswith(".gguf"):
            siblings.append({"rfilename": p})
            size_map[p] = int(entry.get("size") or 0)

    from config import scan_discovered_models
    local_gguf_names = {m.get("name", "").lower() for m in scan_discovered_models().get("llm_models", [])}

    info = _collect_gguf_variants(siblings)
    variants = []
    for fn in info["available_files"]:
        sz = size_map.get(fn, 0)
        trunk_sz = sz
        shard_count = 1
        m = re.match(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", fn, flags=re.IGNORECASE)
        if m:
            prefix, _, total_s = m.groups()
            shard_count = int(total_s)
            sz = sum(size_map.get(f"{prefix}-{idx:05d}-of-{shard_count:05d}.gguf", 0) for idx in range(1, shard_count + 1)) or sz

        size_gb = round(sz / (1024 ** 3), 2) if sz > 0 else None
        # Per Qwen4 multi-shard (2 shard: shard 1 trunk + shard 2 PLE in RAM): la VRAM occupata è il trunk + ~1.8 GB KV
        is_qwen4_split = shard_count == 2 and ("qwen4" in clean_repo.lower() or "qwen4" in fn.lower()) and trunk_sz > 0
        if is_qwen4_split:
            est_vram_gb = round((trunk_sz / (1024 ** 3)) + 1.8, 1)
        elif size_gb:
            est_vram_gb = round(size_gb + 1.5, 1)
        else:
            est_vram_gb = 6.0

        fit = evaluate_hw_fit(est_vram_gb, hw_capacity_gb, "llm")
        qdesc = _describe_quant(fn)
        variants.append({
            "filename": fn,
            "size_gb": size_gb,
            "trunk_gb": round(trunk_sz / (1024 ** 3), 2) if (is_qwen4_split and trunk_sz > 0) else size_gb,
            "shard_count": shard_count,
            "est_vram_gb": est_vram_gb,
            "is_downloaded": os.path.basename(fn).lower() in local_gguf_names,
            **qdesc,
            **fit,
        })
    return {
        "repo_id": clean_repo,
        "revision": clean_rev,
        "variants": variants,
        "mmproj_file": info["mmproj_file"],
        "aux_files": info["aux_files"],
    }


def _strip_yaml_frontmatter(md_text: str) -> str:
    txt = (md_text or "").lstrip()
    if txt.startswith("---"):
        parts = txt.split("\n---", 1)
        if len(parts) == 2:
            return parts[1].lstrip("\r\n ")
    return md_text or ""


def get_hf_repo_detail(repo_id: str, revision: str = "main", hw_capacity_gb: float = 32.0) -> Dict[str, Any]:
    """Recupera descrizione completa (README.md), metadati, branch e tabella quantizzazioni di un repo HF."""
    clean_repo = (repo_id or "").strip().strip("/")
    if not clean_repo or "/" not in clean_repo or ".." in clean_repo:
        raise ValueError("Repo ID non valido (formato atteso: autore/modello)")
    clean_rev = (revision or "main").strip() or "main"

    meta: Dict[str, Any] = {}
    branches: List[str] = ["main"]
    readme_md = ""

    with httpx.Client(timeout=12.0, follow_redirects=True) as client:
        try:
            r_meta = client.get(f"{HF_MODELS_API}/{clean_repo}", headers={"User-Agent": "OmniLocal-AI/2.0"})
            if r_meta.status_code == 200:
                meta = r_meta.json() or {}
        except Exception:
            pass

        try:
            r_refs = client.get(f"{HF_MODELS_API}/{clean_repo}/refs", headers={"User-Agent": "OmniLocal-AI/2.0"})
            if r_refs.status_code == 200:
                refs_d = r_refs.json() or {}
                b_names = [str(b.get("name")) for b in (refs_d.get("branches") or []) if b.get("name")]
                if b_names:
                    branches = b_names
        except Exception:
            pass

        try:
            r_rm = client.get(f"https://huggingface.co/{clean_repo}/raw/{clean_rev}/README.md", headers={"User-Agent": "OmniLocal-AI/2.0"})
            if r_rm.status_code == 200:
                readme_md = _strip_yaml_frontmatter(r_rm.text)[:24000]
        except Exception:
            pass

    files_info = list_hf_repo_files(clean_repo, revision=clean_rev, hw_capacity_gb=hw_capacity_gb)
    if clean_rev not in branches:
        branches.append(clean_rev)

    card_data = meta.get("cardData") or {}
    gguf_meta = meta.get("gguf") or {}
    params_b = _parse_params_billions(clean_repo, gguf_meta.get("total"))
    base_model = card_data.get("base_model")
    if isinstance(base_model, list):
        base_model = ", ".join(str(x) for x in base_model[:3])

    return {
        "repo_id": clean_repo,
        "name": clean_repo.split("/")[-1],
        "author": clean_repo.split("/")[0],
        "revision": clean_rev,
        "branches": branches,
        "downloads": int(meta.get("downloads") or 0),
        "likes": int(meta.get("likes") or 0),
        "pipeline_tag": meta.get("pipeline_tag"),
        "last_modified": meta.get("lastModified"),
        "license": card_data.get("license"),
        "base_model": base_model,
        "tags": [str(t) for t in (meta.get("tags") or [])[:18]],
        "arch": gguf_meta.get("architecture") or "gguf",
        "context_length": gguf_meta.get("context_length"),
        "params_b": params_b,
        "readme": readme_md,
        **files_info,
    }


def _estimate_gguf_vram_gb(
    params_b: Optional[float],
    gguf_file: Optional[str],
    total_file_bytes: Optional[int],
) -> float:
    fname = (gguf_file or "").lower()
    mult = 0.62
    for key, m in _QUANT_MULTIPLIERS:
        if key in fname:
            mult = m
            break

    if params_b and params_b > 0:
        # Peso modello stimato + ~1.0-1.5 GB di KV cache / attivazioni CUDA
        kv_overhead = 0.7 if params_b <= 4 else (1.2 if params_b <= 14 else 1.8)
        return round(params_b * mult + kv_overhead, 1)

    if total_file_bytes and total_file_bytes > 50_000_000:
        return round((total_file_bytes / (1024 ** 3)) + 1.2, 1)

    return 6.0


def _estimate_image_vram_gb(repo_id: str, tags: List[str], params_b: Optional[float]) -> Dict[str, Any]:
    rid = repo_id.lower()
    tag_str = " ".join(tags).lower()

    pipeline = None
    for t in tags:
        if t.startswith("diffusers:"):
            pipeline = t.split(":", 1)[1]
            break

    if "flux" in rid or "fluxpipeline" in tag_str:
        est = 12.0 if "schnell" in rid or "klein" in rid else 18.0
        arch = "FLUX"
    elif "z-image" in rid or "zimage" in tag_str:
        est = 12.0
        arch = "Z-Image"
    elif "qwen" in rid:
        est = 16.0
        arch = "Qwen-Image"
    elif "sdxl" in rid or "xl" in rid or "stable-diffusion-xl" in tag_str or "stablediffusionxlpipeline" in tag_str:
        est = 6.9
        arch = "SDXL"
    elif "sd3" in rid or "stable-diffusion-3" in rid:
        est = 9.5
        arch = "SD3"
    elif params_b and params_b > 0:
        est = round(params_b * 2.1 + 1.5, 1)
        arch = pipeline or "Diffusers"
    else:
        est = 4.2
        arch = pipeline or "SD / Diffusers"

    is_turbo = any(k in rid for k in ("turbo", "schnell", "lightning", "lcm", "hyper"))
    return {"est_vram_gb": est, "arch": arch, "pipeline": pipeline, "is_turbo": is_turbo}


def evaluate_hw_fit(est_vram_gb: float, hw_capacity_gb: float, kind: str) -> Dict[str, Any]:
    cap = max(2.0, float(hw_capacity_gb or 8.0))
    ratio = est_vram_gb / cap

    if ratio <= 0.78:
        tier = "optimal"
        label = f"Perfetto (~{est_vram_gb:.1f} / {cap:.0f} GB)"
        score = int(100 - ratio * 25)
    elif ratio <= 1.12 or (kind == "image" and ratio <= 1.45):
        tier = "tight"
        suffix = " (4-bit / Offload)" if kind == "image" else " (Offload parziale)"
        label = f"Al limite (~{est_vram_gb:.1f} GB){suffix}"
        score = int(68 - (ratio - 0.78) * 45)
    else:
        tier = "heavy"
        label = f"Troppo pesante (~{est_vram_gb:.1f} > {cap:.0f} GB)"
        score = max(0, int(35 - (ratio - 1.12) * 30))

    return {
        "fit_tier": tier,
        "fit_score": max(0, min(100, score)),
        "fit_label": label,
    }


def search_hf_models(
    kind: str,
    query: str = "",
    sort: str = "recommended",
    hw_capacity_gb: float = 32.0,
    hw_name: str = "GPU Server",
    limit: int = 24,
) -> Dict[str, Any]:
    """Interroga HF Hub per modelli LLM (GGUF testo + vision) o Immagini (Diffusers) e valuta il fit HW."""
    is_llm = kind == "llm"
    hf_sort = "downloads"
    if sort == "likes":
        hf_sort = "likes"
    elif sort == "latest":
        hf_sort = "lastModified"
    elif sort == "trending":
        hf_sort = "trendingScore"

    params: List[tuple] = [
        ("filter", "gguf" if is_llm else "diffusers"),
        ("sort", hf_sort),
        ("direction", "-1"),
        ("limit", "40"),
        ("expand[]", "downloads"),
        ("expand[]", "likes"),
        ("expand[]", "tags"),
        ("expand[]", "pipeline_tag"),
        ("expand[]", "lastModified"),
    ]
    if is_llm:
        params.extend([("expand[]", "gguf"), ("expand[]", "siblings")])
    else:
        params.append(("pipeline_tag", "text-to-image"))
        params.append(("expand[]", "safetensors"))

    if query.strip():
        params.append(("search", query.strip()))

    with httpx.Client(timeout=12.0, follow_redirects=True) as client:
        resp = client.get(HF_MODELS_API, params=params, headers={"User-Agent": "OmniLocal-AI/2.0"})
        resp.raise_for_status()
        raw_items = resp.json()

    from config import scan_discovered_models
    scanned = scan_discovered_models()
    local_gguf_names = {m.get("name", "").lower() for m in scanned.get("llm_models", [])}

    import pro_bridge
    _media_mod = pro_bridge.optional_import("media_engine")
    check_model_cached = getattr(_media_mod, "check_model_cached", lambda _repo_id: False)
    results: List[Dict[str, Any]] = []

    for item in raw_items:
        repo_id = item.get("id") or ""
        if not repo_id:
            continue
        rid_l = repo_id.lower()
        tags = [str(t) for t in (item.get("tags") or [])]
        downloads = int(item.get("downloads") or 0)
        likes = int(item.get("likes") or 0)
        pipeline_tag = item.get("pipeline_tag")
        last_modified = item.get("lastModified")

        if is_llm:
            gguf_meta = item.get("gguf") or {}
            arch = str(gguf_meta.get("architecture") or "").lower()
            if not query.strip() and arch in ("dflash", "eagle"):
                continue
            siblings = item.get("siblings") or []
            variants = _collect_gguf_variants(siblings)
            best_file = variants["best_file"]
            if not best_file:
                continue
            params_b = _parse_params_billions(repo_id, gguf_meta.get("total"))
            est_gb = _estimate_gguf_vram_gb(params_b, best_file, gguf_meta.get("totalFileSize"))
            fit = evaluate_hw_fit(est_gb, hw_capacity_gb, "llm")
            is_local = best_file.lower() in local_gguf_names
            is_vision = bool(
                variants["mmproj_file"]
                or pipeline_tag in ("image-text-to-text", "any-to-any")
            )

            results.append({
                "id": repo_id,
                "name": repo_id.split("/")[-1],
                "author": repo_id.split("/")[0] if "/" in repo_id else "",
                "kind": "llm",
                "downloads": downloads,
                "likes": likes,
                "params_b": params_b,
                "est_vram_gb": est_gb,
                "recommended_file": best_file,
                "available_files": variants["available_files"],
                "mmproj_file": variants["mmproj_file"],
                "aux_files": variants["aux_files"],
                "is_vision": is_vision,
                "arch": arch or "gguf",
                "pipeline": pipeline_tag,
                "last_modified": last_modified,
                "context_length": gguf_meta.get("context_length"),
                "is_downloaded": is_local,
                **fit,
            })
        else:
            if "lora" in rid_l or "controlnet" in rid_l or "vae" in rid_l:
                continue
            st_meta = item.get("safetensors") or {}
            params_b = _parse_params_billions(repo_id, st_meta.get("total"))
            img_info = _estimate_image_vram_gb(repo_id, tags, params_b)
            est_gb = img_info["est_vram_gb"]
            fit = evaluate_hw_fit(est_gb, hw_capacity_gb, "image")
            is_local = False
            try:
                is_local = check_model_cached(repo_id)
            except Exception:
                pass

            results.append({
                "id": repo_id,
                "name": repo_id.split("/")[-1],
                "author": repo_id.split("/")[0] if "/" in repo_id else "",
                "kind": "image",
                "downloads": downloads,
                "likes": likes,
                "params_b": params_b,
                "est_vram_gb": est_gb,
                "arch": img_info["arch"],
                "pipeline": img_info["pipeline"],
                "is_turbo": img_info["is_turbo"],
                "is_downloaded": is_local,
                **fit,
            })

    if sort == "recommended":
        tier_rank = {"optimal": 2, "tight": 1, "heavy": 0}
        results.sort(
            key=lambda r: (
                tier_rank.get(r["fit_tier"], 0),
                r["fit_score"] + min(25, math.log10(max(10, r["downloads"])) * 3.5),
                r["downloads"],
            ),
            reverse=True,
        )
    elif sort == "likes":
        results.sort(key=lambda r: r["likes"], reverse=True)
    elif sort in ("latest", "trending"):
        pass  # Mantieni ordinamento HF nativo (lastModified o trendingScore)
    else:
        results.sort(key=lambda r: r["downloads"], reverse=True)

    return {
        "kind": kind,
        "query": query,
        "sort": sort,
        "hw": {
            "name": hw_name,
            "capacity_gb": round(hw_capacity_gb, 1),
        },
        "models": results[:limit],
    }
