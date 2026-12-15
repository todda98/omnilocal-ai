"""
OmniLocal AI - Automatic llama.cpp (llama-server) Bootstrapper
Scarica ed estrae automaticamente i binari ufficiali di llama.cpp da GitHub Releases
nella cartella locale ./bin/ al primo avvio, eliminando la necessità di installazioni manuali.
"""

import os
import re
import sys
import stat
import time
import hashlib
import hmac
import shutil
import zipfile
import tarfile
import platform
import tempfile
import logging
import threading
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
import httpx

from config import PROJECT_ROOT, load_config, save_config, _detect_llama_server

logger = logging.getLogger("omnilocal.llama_bootstrap")

GITHUB_RELEASES_API = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10"
BIN_DIR = PROJECT_ROOT / "bin"

_install_lock = threading.Lock()
_install_state: Dict[str, Any] = {
    "status": "idle",  # idle, checking, downloading, extracting, installed, error
    "progress_pct": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "message": "",
    "release_tag": None,
    "binary_path": None,
    "error": None,
}


def get_binary_name() -> str:
    return "llama-server.exe" if sys.platform == "win32" else "llama-server"


def compute_file_sha256(path: Path) -> str:
    """SHA-256 di un file (spec Fase 1.4: verifica integrita dei binari scaricati)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_asset_digest(computed_hex: str, asset_digest: str) -> bool:
    """True se il digest dichiarato dall'asset GitHub corrisponde a quello calcolato.
    Se l'asset non dichiara nessun digest la verifica si considera superata (il digest
    calcolato viene comunque registrato per audit)."""
    declared = (asset_digest or "").strip().lower()
    if not declared:
        return True
    expected_hex = declared.split(":", 1)[-1].strip().lower()
    if not expected_hex:
        return True
    return hmac.compare_digest(expected_hex, (computed_hex or "").strip().lower())


def get_llama_engine_status() -> Dict[str, Any]:
    """Restituisce lo stato attuale dell'eseguibile llama-server e dell'eventuale download."""
    detected = _detect_llama_server()
    state = dict(_install_state)
    state["installed"] = bool(detected and os.path.isfile(detected))
    state["binary_path"] = detected
    state["bin_dir"] = str(BIN_DIR)
    if state["installed"] and state["status"] == "idle":
        state["status"] = "installed"
        state["progress_pct"] = 100
        state["message"] = f"Pronto ({Path(detected).name})"
    return state


def _detect_nvidia_cuda() -> Tuple[bool, Optional[Tuple[int, int]]]:
    """Verifica la presenza di GPU NVIDIA e la versione CUDA supportata dal driver."""
    try:
        out = subprocess.check_output(
            ["nvidia-smi"], encoding="utf-8", errors="ignore", timeout=3
        )
        import re
        m = re.search(r"CUDA Version:\s*(\d+)\.(\d+)", out)
        if m:
            return True, (int(m.group(1)), int(m.group(2)))
        return True, None
    except Exception:
        return False, None


def _select_release_assets(assets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sceglie gli asset ufficiali più adatti per OS, architettura e GPU."""
    arch = platform.machine().lower()
    is_arm64 = arch in ("arm64", "aarch64")
    arch_tag = "arm64" if is_arm64 else "x64"
    has_nvidia, cuda_ver = _detect_nvidia_cuda()

    def find_asset(prefix: str, required_substrings: List[str]) -> Optional[Dict[str, Any]]:
        for a in assets:
            name = (a.get("name") or "").lower()
            if not a.get("browser_download_url"):
                continue
            if not name.startswith(prefix):
                continue
            if all(sub in name for sub in required_substrings):
                return a
        return None

    selected: List[Dict[str, Any]] = []

    if sys.platform == "win32":
        if has_nvidia and not is_arm64:
            prefer_cu13 = cuda_ver is not None and cuda_ver[0] >= 13
            cuda_main = None
            cuda_rt = None
            cuda_candidates = ["cuda-13", "cuda-12.4", "cuda-12"] if prefer_cu13 else ["cuda-12.4", "cuda-12", "cuda-13"]
            for cu_tag in cuda_candidates:
                cuda_main = find_asset("llama-", [f"bin-win-{cu_tag}", f"-{arch_tag}.zip"])
                if cuda_main:
                    cuda_rt = find_asset("cudart-", [f"bin-win-{cu_tag}", f"-{arch_tag}.zip"])
                    break

            if cuda_main:
                selected.append(cuda_main)
                if cuda_rt:
                    selected.append(cuda_rt)
                return selected

        for fb_pat in [f"bin-win-vulkan-{arch_tag}.zip", f"bin-win-cpu-{arch_tag}.zip"]:
            fb = find_asset("llama-", [fb_pat])
            if fb:
                selected.append(fb)
                return selected
        return selected

    if sys.platform == "darwin":
        for mac_pat in [f"bin-macos-{arch_tag}.tar.gz", "bin-macos-arm64.tar.gz", "bin-macos-x64.tar.gz"]:
            mac = find_asset("llama-", [mac_pat])
            if mac:
                selected.append(mac)
                return selected
        return selected

    # Linux
    if has_nvidia and not is_arm64:
        for cu_tag in ["cuda-12", "cuda-13"]:
            lin_cuda = find_asset("llama-", [f"bin-ubuntu-{cu_tag}", f"-{arch_tag}.tar.gz"])
            if lin_cuda:
                selected.append(lin_cuda)
                rt = find_asset("cudart-", [f"bin-ubuntu-{cu_tag}", f"-{arch_tag}.tar.gz"])
                if rt:
                    selected.append(rt)
                return selected

    for lin_pat in [f"bin-ubuntu-vulkan-{arch_tag}.tar.gz", f"bin-ubuntu-{arch_tag}.tar.gz"]:
        lin_fb = find_asset("llama-", [lin_pat])
        if lin_fb:
            selected.append(lin_fb)
            return selected
    return selected


def _safe_extract_binary_files(archive_path: Path, dest_dir: Path) -> None:
    """Estrae eseguibili e librerie in dest_dir prevenendo ZipSlip / TarSlip (path traversal)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    keep_exts = {".exe", ".dll", ".so", ".dylib"}
    binary_name = get_binary_name()

    def is_wanted_file(filename: str) -> bool:
        base = os.path.basename(filename)
        if not base:
            return False
        ext = os.path.splitext(base)[1].lower()
        return base == binary_name or ext in keep_exts or ".so." in base

    if archive_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                base = os.path.basename(member.filename)
                if not is_wanted_file(base):
                    continue
                target = (dest_dir / base).resolve()
                target.relative_to(dest_resolved)  # Solleva ValueError se tenta traversal
                with zf.open(member, "r") as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    else:
        with tarfile.open(archive_path, "r:*") as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                base = os.path.basename(member.name)
                if not is_wanted_file(base):
                    continue
                target = (dest_dir / base).resolve()
                target.relative_to(dest_resolved)
                src = tf.extractfile(member)
                if src is not None:
                    with src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    if sys.platform != "win32" and (base == binary_name or ".so" in base or base.endswith(".dylib")):
                        os.chmod(target, os.stat(target).st_mode | stat.S_IXUSR | stat.S_IXGRP)


def install_llama_server(force: bool = False, progress_cb=None) -> Dict[str, Any]:
    """
    Scarica ed estrae llama-server + runtime CUDA/ggml ufficiali dentro ./bin/.
    Ritorna lo stato finale con `binary_path`.
    """
    global _install_state

    with _install_lock:
        existing = _detect_llama_server()
        if not force and existing and os.path.isfile(existing):
            _install_state.update({
                "status": "installed",
                "progress_pct": 100,
                "message": f"llama-server già disponibile: {existing}",
                "binary_path": existing,
                "error": None,
            })
            return dict(_install_state)

        try:
            _install_state.update({
                "status": "checking",
                "progress_pct": 2,
                "downloaded_mb": 0.0,
                "total_mb": 0.0,
                "message": "Ricerca ultima release ufficiale di llama.cpp su GitHub...",
                "error": None,
            })
            if progress_cb:
                progress_cb(_install_state["message"])

            headers = {"User-Agent": "OmniLocal-AI/2.0", "Accept": "application/vnd.github+json"}
            with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                resp = client.get(GITHUB_RELEASES_API, headers=headers)
                resp.raise_for_status()
                releases = resp.json()

            target_release = None
            selected_assets: List[Dict[str, Any]] = []
            for rel in releases:
                assets = rel.get("assets") or []
                if len(assets) < 3:
                    continue
                cand = _select_release_assets(assets)
                if cand:
                    target_release = rel
                    selected_assets = cand
                    break

            if not target_release or not selected_assets:
                raise RuntimeError("Nessun binario compatibile trovato nelle release ufficiali di llama.cpp.")

            tag = target_release.get("tag_name", "latest")
            total_bytes = sum(int(a.get("size") or 0) for a in selected_assets)
            total_mb = round(total_bytes / (1024 * 1024), 1)
            _install_state.update({
                "status": "downloading",
                "release_tag": tag,
                "total_mb": total_mb,
                "progress_pct": 5,
                "message": f"Download llama.cpp ({tag}, {total_mb} MB)...",
            })
            if progress_cb:
                progress_cb(_install_state["message"])

            downloaded_total = 0
            with tempfile.TemporaryDirectory(prefix="omnilocal_llama_") as tmpdir:
                tmp_path = Path(tmpdir)
                archive_paths: List[Path] = []

                with httpx.Client(timeout=httpx.Timeout(30.0, read=120.0), follow_redirects=True) as dl_client:
                    for asset in selected_assets:
                        aname = asset["name"]
                        url = asset["browser_download_url"]
                        dest_archive = tmp_path / aname
                        logger.info(f"Download asset llama.cpp: {aname} da {url}")

                        with dl_client.stream("GET", url, headers={"User-Agent": "OmniLocal-AI/2.0"}) as stream:
                            stream.raise_for_status()
                            sha = hashlib.sha256()
                            with open(dest_archive, "wb") as f:
                                for chunk in stream.iter_bytes(chunk_size=1024 * 512):
                                    if not chunk:
                                        continue
                                    f.write(chunk)
                                    sha.update(chunk)
                                    downloaded_total += len(chunk)
                                    pct = 5 + int((downloaded_total / max(total_bytes, 1)) * 80)
                                    _install_state.update({
                                        "downloaded_mb": round(downloaded_total / (1024 * 1024), 1),
                                        "progress_pct": min(85, pct),
                                        "message": f"Download {aname} ({_install_state['downloaded_mb']}/{total_mb} MB)...",
                                    })
                            # Spec Fase 1.4: verifica integrita SHA-256 dell'archivio
                            computed_hex = sha.hexdigest()
                            if not verify_asset_digest(computed_hex, str(asset.get("digest") or "")):
                                raise RuntimeError(
                                    f"Digest SHA-256 non corrispondente per {aname}: "
                                    "file scaricato corrotto o manomesso, installazione annullata."
                                )
                            _install_state[f"sha256::{aname}"] = computed_hex
                        archive_paths.append(dest_archive)

                _install_state.update({
                    "status": "extracting",
                    "progress_pct": 90,
                    "message": f"Estrazione binari llama-server in {BIN_DIR}...",
                })
                if progress_cb:
                    progress_cb(_install_state["message"])

                for arch_file in archive_paths:
                    _safe_extract_binary_files(arch_file, BIN_DIR)

            final_bin = BIN_DIR / get_binary_name()
            if not final_bin.is_file():
                raise FileNotFoundError(f"Estrazione completata ma '{get_binary_name()}' non trovato in {BIN_DIR}.")

            cfg = load_config()
            cfg["llama_server_bin"] = str(final_bin)
            save_config(cfg)

            _install_state.update({
                "status": "installed",
                "progress_pct": 100,
                "message": f"llama.cpp {tag} installato con successo in ./bin/",
                "binary_path": str(final_bin),
                "error": None,
            })
            if progress_cb:
                progress_cb(_install_state["message"])
            return dict(_install_state)

        except Exception as e:
            logger.error(f"Errore bootstrap llama.cpp: {e}")
            _install_state.update({
                "status": "error",
                "error": str(e),
                "message": f"Errore installazione automatica llama.cpp: {e}",
            })
            return dict(_install_state)


# Catalogo GGUF consigliati per PC appena clonati senza modelli locali
LLM_GGUF_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "qwen2.5-3b-instruct",
        "name": "Qwen 2.5 3B Instruct (Starter)",
        "repo_id": "Qwen/Qwen2.5-3B-Instruct-GGUF",
        "filename": "qwen2.5-3b-instruct-q4_k_m.gguf",
        "size_gb": 2.1,
        "min_vram_gb": 4,
        "badge": "Starter Rapido (CPU / 4 GB VRAM)",
        "recommended": True,
    },
    {
        "id": "qwen2.5-7b-instruct",
        "name": "Qwen 2.5 7B Instruct",
        "repo_id": "bartowski/Qwen2.5-7B-Instruct-GGUF",
        "filename": "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        "size_gb": 4.7,
        "min_vram_gb": 6,
        "badge": "Bilanciato (6-8 GB VRAM)",
        "recommended": False,
    },
    {
        "id": "lfm2.5-24b-a2b",
        "name": "LFM 2.5 24B A2B (Flagship)",
        "repo_id": "unsloth/LFM2.5-24B-A2B-GGUF",
        "filename": "LFM2.5-24B-A2B-UD-Q4_K_XL.gguf",
        "size_gb": 14.9,
        "min_vram_gb": 16,
        "badge": "Flagship Alta Qualità (16+ GB VRAM)",
        "recommended": False,
    },
    {
        "id": "atomicchat-qwen4-35b-iq4-xs",
        "name": "Qwen 4 35B-A3B Uncensored (AD-IQ4_XS + Vision)",
        "repo_id": "AtomicChat/Qwen4-35B-A3B-Uncensored-GGUF",
        "revision": "v6",
        "subdir": "Qwen4-35B-A3B-Uncensored-v6",
        "filename": "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00001-of-00002.gguf",
        "extra_files": [
            "Qwen4-35B-A3B-Uncensored-AD-IQ4_XS-00002-of-00002.gguf",
            "mmproj-Qwen4-35B-A3B-BF16.gguf",
            "Qwen4-35B-A3B-Uncensored-Repair-LoRA.gguf",
        ],
        "size_gb": 33.9,
        "min_vram_gb": 24,
        "badge": "32GB VRAM / V100 PLE + Repair-LoRA + Vision",
        "recommended": False,
    },
]

_gguf_dl_lock = threading.Lock()
_gguf_cancel_event = threading.Event()
_gguf_dl_state: Dict[str, Any] = {
    "status": "idle",  # idle, downloading, done, error, cancelled
    "model_id": None,
    "filename": None,
    "progress_pct": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "message": "",
    "error": None,
    "dest_path": None,
    "dest_dir": None,
}


def get_gguf_download_status() -> Dict[str, Any]:
    return dict(_gguf_dl_state)


def cancel_gguf_download() -> Dict[str, Any]:
    """Interrompe il download GGUF attivo e rimuove i file .part/incompleti."""
    _gguf_cancel_event.set()
    if _gguf_dl_state.get("status") == "downloading":
        _gguf_dl_state["message"] = "Annullamento in corso ed eliminazione file parziali..."
    else:
        dest_dir_str = _gguf_dl_state.get("dest_dir")
        if dest_dir_str and os.path.isdir(dest_dir_str):
            for pf in Path(dest_dir_str).glob("*.part"):
                try:
                    pf.unlink()
                except Exception:
                    pass
        _gguf_dl_state.update({
            "status": "cancelled",
            "progress_pct": 0,
            "downloaded_mb": 0.0,
            "message": "Download annullato e file temporanei rimossi.",
            "error": None,
            "dest_path": None,
        })
    return dict(_gguf_dl_state)


def get_gguf_catalog_with_status() -> List[Dict[str, Any]]:
    from config import scan_discovered_models
    found_names = {m.get("name", "").lower(): m.get("path") for m in scan_discovered_models().get("llm_models", [])}
    out = []
    for item in LLM_GGUF_CATALOG:
        entry = dict(item)
        fname_l = item["filename"].lower()
        local_path = found_names.get(fname_l)
        entry["is_downloaded"] = bool(local_path and os.path.isfile(local_path))
        entry["local_path"] = local_path
        out.append(entry)
    return out


def _expand_gguf_download_files(target: Dict[str, Any]) -> List[str]:
    """Restituisce l'elenco ordinato di file GGUF da scaricare (primario + shard fratelli + extra)."""
    primary = os.path.basename(str(target.get("filename") or "").strip())
    files: List[str] = [primary] if primary else []
    m = re.match(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", primary, flags=re.IGNORECASE)
    if m:
        prefix, _, total_s = m.groups()
        total = int(total_s)
        if 2 <= total <= 16:
            for idx in range(1, total + 1):
                shard_name = f"{prefix}-{idx:05d}-of-{total:05d}.gguf"
                if shard_name not in files:
                    files.append(shard_name)
    for extra in target.get("extra_files") or []:
        ex_name = os.path.basename(str(extra or "").strip())
        if ex_name and ex_name not in files:
            files.append(ex_name)
    return files


def download_gguf_model(
    model_id: str,
    repo_id: Optional[str] = None,
    filename: Optional[str] = None,
    size_gb: Optional[float] = None,
    revision: Optional[str] = None,
    extra_files: Optional[List[str]] = None,
    dest_dir_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Scarica un modello GGUF (anche multi-shard / companion PLE / mmproj) nella cartella scelta."""
    global _gguf_dl_state
    from config import get_default_llm_download_dir, register_model_dir, validate_download_dir

    target = next((m for m in LLM_GGUF_CATALOG if m["id"] == model_id), None)
    if not target:
        if not (repo_id and filename and "/" in repo_id and filename.lower().endswith(".gguf")):
            return {"success": False, "error": f"Modello GGUF '{model_id}' non presente nel catalogo."}
        safe_fname = os.path.basename(filename.strip())
        if not safe_fname or ".." in safe_fname:
            return {"success": False, "error": "Nome file GGUF non valido."}
        safe_extras = [
            os.path.basename(str(x).strip())
            for x in (extra_files or [])
            if x and os.path.basename(str(x).strip()).lower().endswith(".gguf") and ".." not in str(x)
        ]
        safe_repo_dir = re.sub(r"[^a-zA-Z0-9._-]", "_", repo_id.strip().split("/")[-1])
        target = {
            "id": model_id or repo_id,
            "name": repo_id.split("/")[-1],
            "repo_id": repo_id.strip(),
            "revision": (revision or "main").strip() or "main",
            "subdir": safe_repo_dir,
            "filename": safe_fname,
            "extra_files": safe_extras,
            "size_gb": float(size_gb or 4.5),
        }

    try:
        base_llm_dir = validate_download_dir(dest_dir_override) if dest_dir_override else get_default_llm_download_dir()
    except ValueError as ve:
        return {"success": False, "error": str(ve)}

    with _gguf_dl_lock:
        if _gguf_dl_state.get("status") == "downloading":
            return {"success": False, "error": "Un altro download GGUF è già in corso.", "state": dict(_gguf_dl_state)}

        _gguf_cancel_event.clear()
        subdir = os.path.basename(str(target.get("subdir") or "").strip())
        dest_dir = (base_llm_dir / subdir) if subdir else base_llm_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        register_model_dir(base_llm_dir)

        files_to_download = _expand_gguf_download_files(target)
        dest_file = dest_dir / files_to_download[0]
        revision = str(target.get("revision") or "main").strip() or "main"

        missing_files = [
            fn for fn in files_to_download
            if not ((dest_dir / fn).is_file() and (dest_dir / fn).stat().st_size > 1024 * 1024)
        ]
        if not missing_files:
            _gguf_dl_state.update({
                "status": "done",
                "model_id": model_id,
                "filename": files_to_download[0],
                "progress_pct": 100,
                "message": f"{target['name']} già presente in {dest_dir}.",
                "error": None,
                "dest_path": str(dest_file),
                "dest_dir": str(dest_dir),
            })
            return {"success": True, "state": dict(_gguf_dl_state)}

        estimated_total_mb = round(float(target["size_gb"]) * 1024, 1)
        _gguf_dl_state.update({
            "status": "downloading",
            "model_id": model_id,
            "filename": files_to_download[0],
            "progress_pct": 1,
            "downloaded_mb": 0.0,
            "total_mb": estimated_total_mb,
            "message": f"Avvio download {target['name']} in {dest_dir}...",
            "error": None,
            "dest_path": None,
            "dest_dir": str(dest_dir),
        })

        active_part: Optional[Path] = None
        created_files: List[Path] = []
        try:
            headers = {"User-Agent": "OmniLocal-AI/2.0"}
            completed_bytes = 0
            primary_sha = ""
            with httpx.Client(timeout=httpx.Timeout(30.0, read=180.0), follow_redirects=True) as client:
                file_sizes: Dict[str, int] = {}
                for fn in files_to_download:
                    if _gguf_cancel_event.is_set():
                        raise RuntimeError("__CANCELLED__")
                    fdest = dest_dir / fn
                    if fdest.is_file() and fdest.stat().st_size > 1024 * 1024:
                        sz = int(fdest.stat().st_size)
                        file_sizes[fn] = sz
                        completed_bytes += sz
                    else:
                        try:
                            hr = client.head(
                                f"https://huggingface.co/{target['repo_id']}/resolve/{revision}/{fn}",
                                headers=headers,
                            )
                            file_sizes[fn] = int(hr.headers.get("content-length") or 0)
                        except Exception:
                            file_sizes[fn] = 0
                total_bytes = sum(file_sizes.values()) or int(float(target["size_gb"]) * (1024 ** 3))
                total_mb = round(total_bytes / (1024 * 1024), 1)

                for idx, fn in enumerate(files_to_download, start=1):
                    if _gguf_cancel_event.is_set():
                        raise RuntimeError("__CANCELLED__")
                    fdest = dest_dir / fn
                    if fdest.is_file() and fdest.stat().st_size > 1024 * 1024:
                        continue
                    part_file = dest_dir / f"{fn}.part"
                    active_part = part_file
                    url = f"https://huggingface.co/{target['repo_id']}/resolve/{revision}/{fn}"
                    with client.stream("GET", url, headers=headers) as stream:
                        stream.raise_for_status()
                        if not file_sizes.get(fn):
                            clen = int(stream.headers.get("content-length") or 0)
                            if clen > 0:
                                file_sizes[fn] = clen
                                total_bytes = max(total_bytes, sum(file_sizes.values()))
                                total_mb = round(total_bytes / (1024 * 1024), 1)
                        sha = hashlib.sha256()
                        file_bytes = 0
                        with open(part_file, "wb") as f:
                            for chunk in stream.iter_bytes(chunk_size=1024 * 1024):
                                if _gguf_cancel_event.is_set():
                                    raise RuntimeError("__CANCELLED__")
                                if not chunk:
                                    continue
                                f.write(chunk)
                                sha.update(chunk)
                                file_bytes += len(chunk)
                                cur_total_dl = completed_bytes + file_bytes
                                pct = min(99, max(1, int((cur_total_dl / max(total_bytes, 1)) * 100)))
                                dl_mb = round(cur_total_dl / (1024 * 1024), 1)
                                prefix_lbl = f"[{idx}/{len(files_to_download)}] " if len(files_to_download) > 1 else ""
                                _gguf_dl_state.update({
                                    "downloaded_mb": dl_mb,
                                    "total_mb": total_mb,
                                    "progress_pct": pct,
                                    "message": f"{prefix_lbl}{fn}: {dl_mb}/{total_mb} MB ({pct}%)",
                                })
                        computed_hex = sha.hexdigest()
                        if idx == 1:
                            if not verify_asset_digest(computed_hex, str(target.get("sha256") or "")):
                                raise RuntimeError(
                                    f"Digest SHA-256 non corrispondente per {fn}: "
                                    "file scaricato corrotto o manomesso, download annullato."
                                )
                            primary_sha = computed_hex
                        part_file.replace(fdest)
                        created_files.append(fdest)
                        active_part = None
                        completed_bytes += file_bytes

            if primary_sha:
                _gguf_dl_state["sha256"] = primary_sha
            _gguf_dl_state.update({
                "status": "done",
                "progress_pct": 100,
                "message": f"{target['name']} scaricato in {dest_dir} e pronto!",
                "error": None,
                "dest_path": str(dest_file),
                "dest_dir": str(dest_dir),
            })
            return {"success": True, "state": dict(_gguf_dl_state)}
        except Exception as e:
            if active_part and active_part.is_file():
                try:
                    active_part.unlink()
                except Exception:
                    pass
            if str(e) == "__CANCELLED__":
                for cf in created_files:
                    if cf.is_file():
                        try:
                            cf.unlink()
                        except Exception:
                            pass
                if subdir and dest_dir.is_dir() and not any(dest_dir.iterdir()):
                    try:
                        dest_dir.rmdir()
                    except Exception:
                        pass
                _gguf_dl_state.update({
                    "status": "cancelled",
                    "progress_pct": 0,
                    "downloaded_mb": 0.0,
                    "error": None,
                    "dest_path": None,
                    "message": "Download annullato e file temporanei eliminati.",
                })
                return {"success": False, "cancelled": True, "state": dict(_gguf_dl_state)}
            _gguf_dl_state.update({
                "status": "error",
                "error": str(e),
                "message": f"Errore download {target['name']}: {e}",
            })
            return {"success": False, "error": str(e), "state": dict(_gguf_dl_state)}
