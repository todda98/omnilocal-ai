"""
OmniLocal AI - Bulletproof Llama-Server & GPU Model Manager
Gestisce il ciclo di vita di llama-server, l'offloading completo su GPU del server (CUDA),
il caricamento automatico di Qwen 3.8 27B Vision, lo switch dinamico dei modelli e
la telemetria hardware in tempo reale.
"""

import json
import os
import re
import shlex
import sys
import time
import socket
import shutil
import logging
import threading
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List
import httpx

from config import load_config, scan_discovered_models, _detect_llama_server

logger = logging.getLogger("omnilocal.llama_manager")
logging.basicConfig(level=logging.INFO)

class LlamaServerManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(LlamaServerManager, cls).__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.proc: Optional[subprocess.Popen] = None
        self.status: str = "stopped"  # "stopped", "loading", "ready", "error"
        self.status_message: str = "Inattivo"
        self.current_model_info: Optional[Dict[str, Any]] = None
        self.port: int = 8080
        self.server_url: str = "http://127.0.0.1:8080"
        self.active_log: List[str] = []
        self._monitor_thread: Optional[threading.Thread] = None
        self._flags_cache: Dict[str, set] = {}
        self._ensure_cuda_dlls_configured()

    def _ensure_cuda_dlls_configured(self):
        """Assicura che le DLL di CUDA (cudart, cublas, cublasLt) siano in PATH e accanto al binario."""
        llama_bin = self.get_binary_path()
        if not llama_bin:
            return

        bin_dir = Path(llama_bin).parent
        torch_lib = self.get_torch_lib_dir()
        
        # Copia preventiva delle DLL se non presenti nella cartella del binario
        if torch_lib and Path(torch_lib).is_dir():
            for dll in ["cublas64_12.dll", "cublasLt64_12.dll", "cudart64_12.dll"]:
                src = Path(torch_lib) / dll
                dst = bin_dir / dll
                if src.is_file() and not dst.is_file():
                    try:
                        shutil.copy2(src, dst)
                        logger.info(f"Copiata DLL CUDA essenziale: {dll} -> {bin_dir}")
                    except Exception as e:
                        logger.warning(f"Errore copia {dll}: {e}")

    def get_torch_lib_dir(self) -> Optional[str]:
        """Trova la cartella torch/lib contenente le DLL CUDA."""
        try:
            import site
            for p in site.getsitepackages():
                cand = Path(p) / "torch" / "lib"
                if cand.is_dir() and (cand / "cudart64_12.dll").is_file():
                    return str(cand)
        except Exception:
            pass

        # Percorso noto dell'ambiente unsloth studio
        home = Path.home()
        cand = home / ".unsloth" / "studio" / "unsloth_studio" / "Lib" / "site-packages" / "torch" / "lib"
        if cand.is_dir() and (cand / "cudart64_12.dll").is_file():
            return str(cand)
        return None

    def get_binary_path(self) -> Optional[str]:
        """Restituisce il percorso assoluto di llama-server.exe."""
        cfg = load_config()
        configured = cfg.get("llama_server_bin")
        if configured and os.path.isfile(configured):
            return configured
        detected = _detect_llama_server()
        if detected and os.path.isfile(detected):
            return detected
        return None

    def get_gpu_telemetry(self) -> Dict[str, Any]:
        """Restituisce telemetria accurata e in tempo reale della GPU/RAM su NVIDIA, Apple Silicon, AMD o CPU."""
        telemetry = {
            "name": "Host System",
            "vram_total_mb": 0,
            "vram_used_mb": 0,
            "vram_free_mb": 0,
            "gpu_util_percent": 0,
            "temperature_c": 0,
            "power_w": 0,
            "cuda_available": False,
            "backend": "cpu",
            "compute_cap": "",
            "vram_warning": "",
        }

        def _attach_vram_warning(tel: Dict[str, Any]) -> Dict[str, Any]:
            used_mb = int(tel.get("vram_used_mb") or 0)
            tot_mb = int(tel.get("vram_total_mb") or 0)
            llama_running = bool(self.proc is not None and self.proc.poll() is None)
            if tot_mb > 0 and used_mb > 4096 and not llama_running:
                used_gb = round(used_mb / 1024, 1)
                free_gb = round(int(tel.get("vram_free_mb") or 0) / 1024, 1)
                tel["vram_warning"] = (
                    f"Un altro motore/processo sta occupando {used_gb} GB di VRAM ({free_gb} GB liberi). "
                    "Chiudi l'altro runtime (es. Strata, ninfer o Diffusers) prima di caricare un modello grande."
                )
            return tel

        # Tentativo 1: nvidia-smi veloce (NVIDIA CUDA)
        try:
            cmd = [
                "nvidia-smi",
                "--query-gpu=name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu,power.draw,compute_cap",
                "--format=csv,noheader,nounits"
            ]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2)
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 7:
                    def _safe_int(val: str) -> int:
                        try:
                            return int(float(val))
                        except Exception:
                            return 0
                    telemetry["name"] = parts[0]
                    telemetry["vram_total_mb"] = _safe_int(parts[1])
                    telemetry["vram_used_mb"] = _safe_int(parts[2])
                    telemetry["vram_free_mb"] = _safe_int(parts[3])
                    telemetry["gpu_util_percent"] = _safe_int(parts[4])
                    telemetry["temperature_c"] = _safe_int(parts[5])
                    telemetry["power_w"] = _safe_int(parts[6])
                    if len(parts) >= 8 and parts[7] and parts[7].lower() not in ("[n/a]", "n/a"):
                        telemetry["compute_cap"] = parts[7]
                    telemetry["cuda_available"] = True
                    telemetry["backend"] = "cuda"
                    return _attach_vram_warning(telemetry)
        except Exception:
            pass

        # Tentativo 2: rocm-smi su GPU AMD Linux
        try:
            res = subprocess.run(
                ["rocm-smi", "--showproductname", "--showmeminfo", "vram", "--json"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=2
            )
            if res.returncode == 0 and res.stdout.strip().startswith("{"):
                data = json.loads(res.stdout)
                first_card = next(iter(data.values()), {})
                tot_b = int(first_card.get("VRAM Total Memory (B)", 0) or 0)
                used_b = int(first_card.get("VRAM Total Used Memory (B)", 0) or 0)
                if tot_b > 0:
                    telemetry["name"] = first_card.get("Card Series") or "AMD Radeon GPU"
                    telemetry["vram_total_mb"] = tot_b // (1024 * 1024)
                    telemetry["vram_used_mb"] = used_b // (1024 * 1024)
                    telemetry["vram_free_mb"] = max(0, (tot_b - used_b) // (1024 * 1024))
                    telemetry["backend"] = "rocm"
                    return telemetry
        except Exception:
            pass

        # Tentativo 3: PyTorch CUDA / Apple MPS se disponibile nell'ambiente
        try:
            import torch
            if torch.cuda.is_available():
                telemetry["name"] = torch.cuda.get_device_name(0)
                tot = torch.cuda.get_device_properties(0).total_memory // (1024 * 1024)
                alloc = torch.cuda.memory_allocated(0) // (1024 * 1024)
                cap = torch.cuda.get_device_capability(0)
                telemetry["compute_cap"] = f"{cap[0]}.{cap[1]}"
                telemetry["vram_total_mb"] = tot
                telemetry["vram_used_mb"] = alloc
                telemetry["vram_free_mb"] = max(0, tot - alloc)
                telemetry["cuda_available"] = True
                telemetry["backend"] = "cuda"
                return _attach_vram_warning(telemetry)
            if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
                import psutil
                vm = psutil.virtual_memory()
                telemetry["name"] = "Apple Silicon (Metal Unified)"
                telemetry["vram_total_mb"] = int(vm.total // (1024 * 1024))
                telemetry["vram_used_mb"] = int(vm.used // (1024 * 1024))
                telemetry["vram_free_mb"] = int(vm.available // (1024 * 1024))
                telemetry["backend"] = "mps"
                return telemetry
        except Exception:
            pass

        # Tentativo 4: Fallback onesto RAM di sistema + nome CPU/GPU OS via psutil
        try:
            import platform
            import psutil
            vm = psutil.virtual_memory()
            tot_mb = int(vm.total // (1024 * 1024))
            avail_mb = int(vm.available // (1024 * 1024))
            used_mb = max(0, tot_mb - avail_mb)
            arch_label = "Apple Silicon" if (sys.platform == "darwin" and platform.machine() == "arm64") else (platform.processor() or platform.machine() or "CPU Host")
            telemetry["name"] = f"{arch_label} ({round(tot_mb / 1024)}GB RAM)"
            telemetry["vram_total_mb"] = tot_mb
            telemetry["vram_used_mb"] = used_mb
            telemetry["vram_free_mb"] = avail_mb
            telemetry["backend"] = "mps" if sys.platform == "darwin" else "cpu"
        except Exception:
            pass

        return telemetry

    def find_flagship_model(self) -> Tuple[Optional[str], Optional[str]]:
        """Trova il modello di punta (LFM2.5 24B o alternativo) e il rispettivo proiettore su disco."""
        scanned = scan_discovered_models()
        main_model = None
        mmproj = None

        # 1. Cerca prima LFM2.5 24B (modello principale verificato in italiano)
        for m in scanned.get("llm_models", []):
            name_lower = m["name"].lower()
            if "lfm" in name_lower and "24b" in name_lower:
                main_model = m["path"]
                break

        # Fallback su qualsiasi altro LLM se LFM non trovato
        if not main_model:
            for m in scanned.get("llm_models", []):
                name_lower = m["name"].lower()
                if "dflash" in name_lower or "mmproj" in name_lower or "flux" in name_lower:
                    continue
                main_model = m["path"]
                break

        # 2. Cerca eventuale mmproj se presente
        for m in scanned.get("llm_models", []):
            name_lower = m["name"].lower()
            if "mmproj" in name_lower:
                mmproj = m["path"]
                break

        return main_model, mmproj

    @staticmethod
    def _find_matching_mmproj(model_path: str, explicit_mmproj: Optional[str] = None) -> Optional[str]:
        """Abbina un file mmproj solo se compatibile con il modello GGUF selezionato."""
        if explicit_mmproj and os.path.isfile(explicit_mmproj):
            m_name = Path(model_path).name.lower()
            mm_name = Path(explicit_mmproj).name.lower()
            if Path(model_path).parent == Path(explicit_mmproj).parent:
                return explicit_mmproj
            if ("qwen3.8" in m_name and "qwen3.8" in mm_name) or ("qwen3-vl" in m_name and "qwen3-vl" in mm_name) or ("qwen2-vl" in m_name and "qwen2-vl" in mm_name) or ("inkling" in m_name and "inkling" in mm_name):
                return explicit_mmproj
        p = Path(model_path)
        m_low = p.name.lower()
        # Evita di abbinare mmproj Qwen a modelli non-vision (es. LFM2.5)
        if "lfm" in m_low:
            return None
        try:
            for cand in p.parent.glob("*mmproj*.gguf"):
                if cand.is_file():
                    return str(cand)
        except Exception:
            pass
        return None

    @staticmethod
    def _estimate_model_bundle_mb(model_path: str) -> int:
        """Stima la dimensione totale su disco del GGUF (inclusi split shard ed eventuali tabelle engram)."""
        p = Path(model_path)
        total_bytes = 0
        try:
            total_bytes = p.stat().st_size
            parent = p.parent
            # Modelli split GGUF (es. *-00001-of-00002.gguf) nella stessa cartella
            stem_lower = p.name.lower()
            if "-00001-of-" in stem_lower:
                prefix = p.name.split("-00001-of-")[0]
                siblings = list(parent.glob(f"{prefix}-*-of-*.gguf"))
                if siblings:
                    total_bytes = sum(s.stat().st_size for s in siblings if s.is_file())
            # Eventuali tabelle Engram affiancate (es. snapshot/engram/*.gguf)
            engram_dir = parent / "engram"
            if engram_dir.is_dir():
                total_bytes += sum(e.stat().st_size for e in engram_dir.glob("*.gguf") if e.is_file())
        except OSError:
            pass
        return int(total_bytes // (1024 * 1024))

    @staticmethod
    def _inspect_gguf_ple_layout(model_path: str) -> Dict[str, Any]:
        """Rileva shard PLE (per_layer_token_embd.weight), file ngram separati e Repair-LoRA per Qwen4."""
        p = Path(model_path)
        parent = p.parent
        info: Dict[str, Any] = {
            "vram_model_mb": 0,
            "total_disk_mb": 0,
            "shard2_is_ple": False,
            "ple_shard_path": None,
            "ngram_path": None,
            "repair_lora_path": None,
            "is_qwen4": "qwen4" in p.name.lower() or "qwen-4" in p.name.lower(),
        }
        try:
            shard1_mb = int(p.stat().st_size // (1024 * 1024))
            info["vram_model_mb"] = shard1_mb
            info["total_disk_mb"] = shard1_mb
            if "-00001-of-" in p.name.lower():
                prefix = p.name.split("-00001-of-")[0]
                siblings = sorted(parent.glob(f"{prefix}-*-of-*.gguf"))
                non_first = [s for s in siblings if s.resolve() != p.resolve() and s.is_file()]
                if len(non_first) == 1:
                    s2 = non_first[0]
                    s2_mb = int(s2.stat().st_size // (1024 * 1024))
                    info["total_disk_mb"] += s2_mb
                    try:
                        with open(s2, "rb") as fh:
                            head = fh.read(524288)
                        if b"per_layer_token_embd" in head:
                            info["shard2_is_ple"] = True
                            info["ple_shard_path"] = str(s2)
                            info["is_qwen4"] = True
                        else:
                            info["vram_model_mb"] += s2_mb
                    except OSError:
                        info["vram_model_mb"] += s2_mb
                elif non_first:
                    extra_mb = sum(int(s.stat().st_size // (1024 * 1024)) for s in non_first)
                    info["total_disk_mb"] += extra_mb
                    info["vram_model_mb"] += extra_mb

            for cand in sorted(parent.glob("*.gguf")):
                low = cand.name.lower()
                if "ngram" in low and not re.search(r"-\d{5}-of-\d{5}\.gguf$", low):
                    info["ngram_path"] = str(cand)
                    info["is_qwen4"] = True
                elif "repair" in low and "lora" in low:
                    info["repair_lora_path"] = str(cand)
        except OSError:
            pass
        return info

    def _get_supported_flags(self, llama_bin: Optional[str]) -> set:
        """Cache dei flag CLI supportati dal binario llama-server (compatibilita' build Unsloth/upstream)."""
        if not llama_bin:
            return set()
        if llama_bin in self._flags_cache:
            return self._flags_cache[llama_bin]
        supported: set = set()
        try:
            res = subprocess.run([llama_bin, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=8)
            txt = res.stdout or ""
            for flag in (
                "--fit", "-fitc", "--moe-cache-mib", "--load-mode", "--lazy-mode", "--cache-ram",
                "-fa", "--flash-attn", "-ctk", "-ctv", "--ple", "--spec-type", "--spec-draft-n-max", "--lora",
            ):
                if flag in txt:
                    supported.add(flag)
        except Exception:
            pass
        self._flags_cache[llama_bin] = supported
        return supported

    @staticmethod
    def _build_memory_offload_args(
        model_path: str,
        model_size_mb: int,
        vram_free_mb: int,
        ctx_size: int,
        requested_ngl: int,
        supported_flags: Optional[set] = None,
        shard2_is_ple: bool = False,
    ) -> List[str]:
        """Calcola i flag llama-server per SSD mmap + lazy-mode (PLE) e fit dinamico su VRAM/RAM."""
        flags = supported_flags if supported_flags is not None else {
            "--fit", "-fitc", "--moe-cache-mib", "--load-mode", "--lazy-mode", "--cache-ram"
        }
        # Margine prudenziale di 2 GB in VRAM per KV cache e overhead CUDA
        needs_offload = model_size_mb > max(4096, vram_free_mb - 2048)

        if needs_offload:
            fit_ctx = min(ctx_size, 32768 if vram_free_mb >= 16000 else 8192)
            args = ["-ngl", "auto" if "--fit" in flags else str(requested_ngl)]
            if "--fit" in flags:
                args.extend(["--fit", "on"])
            if "-fitc" in flags:
                args.extend(["-fitc", str(fit_ctx)])
            if "--moe-cache-mib" in flags:
                args.extend(["--moe-cache-mib", "auto"])
            if "--load-mode" in flags:
                args.extend(["--load-mode", "mmap"])
            if "--lazy-mode" in flags:
                args.extend(["--lazy-mode", "on"])
            if "--cache-ram" in flags:
                args.extend(["--cache-ram", "auto"])
        else:
            effective_ngl = requested_ngl
            if effective_ngl >= 50 and vram_free_mb < 20000:
                effective_ngl = 35
                logger.info(
                    f"VRAM libera ({vram_free_mb} MB) < 20GB: calibrazione n_gpu_layers impostata a {effective_ngl}."
                )
            args = ["-ngl", str(effective_ngl)]
            if "--load-mode" in flags:
                args.extend(["--load-mode", "mmap"])
            if "--lazy-mode" in flags:
                # Per Qwen4 PLE shard 2 in RAM/streaming: lazy-mode=on evita di saturare la VRAM con la tabella per-layer
                args.extend(["--lazy-mode", "on" if shard2_is_ple else "auto"])
            if "--cache-ram" in flags:
                args.extend(["--cache-ram", "auto"])

        logger.info(
            f"Strategia memoria llama-server (vram_model={model_size_mb}MB, vram_free={vram_free_mb}MB, ple_shard={shard2_is_ple}, offload={needs_offload}): {' '.join(args)}"
        )
        return args

    @staticmethod
    def _build_hardware_runtime_args(
        *,
        ctx_size: int,
        free_mb: int,
        vram_model_mb: int,
        telemetry: Dict[str, Any],
        supported_flags: set,
        layout_info: Dict[str, Any],
        settings_dict: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[str], Dict[str, Any]]:
        """Costruisce i flag ottimali per la GPU/OS rilevati e per eventuali override utente."""
        cfg = settings_dict or {}
        fa_pref = str(cfg.get("llama_flash_attn") or "auto").strip().lower()
        kv_pref = str(cfg.get("llama_kv_cache") or "auto").strip().lower()
        ple_pref = str(cfg.get("llama_ple_mtp") or "auto").strip().lower()
        extra_raw = str(cfg.get("llama_extra_args") or "").strip()

        backend = str(telemetry.get("backend") or "cpu").lower()
        cc_raw = str(telemetry.get("compute_cap") or "").strip()
        try:
            cc_val = float(cc_raw) if cc_raw else 0.0
        except ValueError:
            cc_val = 0.0

        # Auto Flash Attention: Volta sm_70 (V100) o superiore + Apple Metal
        if fa_pref in ("on", "off"):
            eff_fa = fa_pref
        else:
            eff_fa = "on" if ((backend == "cuda" and cc_val >= 7.0) or backend == "mps") else "auto"

        # Auto KV Cache: su contesti >= 16K o margine VRAM ridotto usa q8_0 per dimezzare la memoria KV
        if kv_pref in ("f16", "q8_0", "q4_0"):
            eff_kv = kv_pref
        else:
            tight_vram = vram_model_mb > 0 and free_mb < (vram_model_mb + 10240)
            if eff_fa == "on" and (ctx_size >= 16384 or tight_vram):
                eff_kv = "q8_0"
            else:
                eff_kv = "f16"

        # Quantizzazione KV in llama.cpp richiede Flash Attention attiva
        if eff_kv != "f16":
            eff_fa = "on"

        args: List[str] = []
        if "-fa" in supported_flags or "--flash-attn" in supported_flags:
            args.extend(["-fa", eff_fa])
        if eff_kv != "f16" and "-ctk" in supported_flags and "-ctv" in supported_flags:
            args.extend(["-ctk", eff_kv, "-ctv", eff_kv])

        use_ple_mtp = ple_pref == "on" or (ple_pref == "auto" and bool(layout_info.get("is_qwen4")))
        applied_mtp = False
        if use_ple_mtp:
            if layout_info.get("ngram_path") and "--ple" in supported_flags:
                args.extend(["--ple", str(layout_info["ngram_path"])])
            if layout_info.get("repair_lora_path") and "--lora" in supported_flags:
                args.extend(["--lora", str(layout_info["repair_lora_path"])])
            if "--spec-type" in supported_flags:
                args.extend(["--spec-type", "draft-mtp"])
                if "--spec-draft-n-max" in supported_flags:
                    args.extend(["--spec-draft-n-max", "2"])
                applied_mtp = True

        # Adapter LoRA personale (training mensile): caricato solo se il file esiste
        # e llama-server supporta --lora. Disattivabile svuotando personal_lora_path.
        personal_lora_applied = ""
        try:
            personal_lora_raw = str(cfg.get("personal_lora_path") or "").strip()
            if personal_lora_raw and "--lora" in supported_flags:
                personal_lora = Path(personal_lora_raw)
                if personal_lora.is_file():
                    try:
                        scale_val = float(str(cfg.get("personal_lora_scale") or "1").strip())
                    except (TypeError, ValueError):
                        scale_val = 1.0
                    if abs(scale_val - 1.0) > 1e-6 and "--lora-scaled" in supported_flags:
                        args.extend(["--lora-scaled", str(personal_lora), str(scale_val)])
                    else:
                        args.extend(["--lora", str(personal_lora)])
                    personal_lora_applied = str(personal_lora)
                else:
                    logger.warning("Adapter personale ignorato: file non trovato o non valido (%s)", personal_lora_raw)
        except Exception:
            logger.exception("Errore lettura adapter personale")

        # Flag extra avanzati dell'utente (whitelist token safe, no metacaratteri shell)
        if extra_raw:
            try:
                parsed_extra = shlex.split(extra_raw)
                safe_extra: List[str] = []
                for tok in parsed_extra:
                    if len(tok) > 200 or any(ch in tok for ch in (";", "&", "|", "`", "$", ">", "<")):
                        continue
                    safe_extra.append(tok)
                args.extend(safe_extra)
            except ValueError:
                pass

        meta = {
            "flash_attn": eff_fa,
            "kv_cache": eff_kv,
            "spec_mtp": applied_mtp,
            "compute_cap": cc_raw or backend,
            "personal_lora": personal_lora_applied,
        }
        return args, meta

    def _find_available_port(self, preferred: int = 8080) -> int:
        """Restituisce una porta libera partendo da preferred (es. 8080 -> 8081...), evitando collisioni su 0.0.0.0."""
        for port in range(preferred, preferred + 20):
            # Verifica se qualcosa è già in ascolto su 127.0.0.1:port
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
                probe.settimeout(0.2)
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    continue
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind(("0.0.0.0", port))
                    return port
                except OSError:
                    continue
        return preferred

    def _get_configured_ctx_size(self, fallback: int = 51200) -> int:
        try:
            from database import get_settings
            raw = int(get_settings().get("context_window", fallback))
            return max(4096, min(raw, 131072))
        except Exception:
            return fallback

    def start_model(
        self,
        model_path: Optional[str] = None,
        mmproj_path: Optional[str] = None,
        ctx_size: Optional[int] = None,
        n_gpu_layers: int = 99
    ) -> bool:
        """Avvia llama-server con il modello specificato su GPU (CUDA/Vulkan/Metal), scaricandolo al primo avvio se assente."""
        telemetry = self.get_gpu_telemetry()
        total_vram_mb = int(telemetry.get("vram_total_mb") or 0)
        requested_ctx = ctx_size or self._get_configured_ctx_size(51200)
        if total_vram_mb and total_vram_mb < 14000 and requested_ctx > 16384:
            logger.info(f"VRAM totale ({total_vram_mb} MB) < 14GB: ridimensionamento automatico ctx_size a 16384.")
            requested_ctx = 16384
        ctx_size = requested_ctx
        llama_bin = self.get_binary_path()
        if not llama_bin or not os.path.isfile(llama_bin):
            logger.info("llama-server non trovato localmente: avvio download automatico da GitHub Releases...")
            self.status = "loading"
            self.status_message = "Primo avvio: download automatico motore llama.cpp..."
            try:
                from llama_bootstrap import install_llama_server
                res = install_llama_server(
                    force=False,
                    progress_cb=lambda msg: setattr(self, "status_message", msg)
                )
                llama_bin = res.get("binary_path") or self.get_binary_path()
            except Exception as e:
                logger.error(f"Bootstrap automatico llama.cpp fallito: {e}")

        if not llama_bin or not os.path.isfile(llama_bin):
            self.status = "error"
            self.status_message = "Eseguibile llama-server non trovato e download automatico fallito."
            logger.error(self.status_message)
            return False

        if not model_path:
            model_path, detected_mmproj = self.find_flagship_model()
            if not mmproj_path:
                mmproj_path = detected_mmproj

        if not model_path or not os.path.isfile(model_path):
            if os.environ.get("OMNILOCAL_AUTO_DOWNLOAD_GGUF", "1") != "0":
                logger.info("Nessun modello GGUF locale rilevato: avvio download automatico starter Qwen 2.5 3B GGUF...")
                self.status = "loading"
                self.status_message = "Primo avvio: download modello chat starter Qwen 2.5 3B (2.1 GB)..."
                try:
                    from llama_bootstrap import download_gguf_model
                    dl_res = download_gguf_model("qwen2.5-3b-instruct")
                    dl_path = (dl_res.get("state") or {}).get("dest_path")
                    if dl_path and os.path.isfile(dl_path):
                        model_path = dl_path
                except Exception as e:
                    logger.error(f"Auto-download GGUF starter fallito: {e}")

        if not model_path or not os.path.isfile(model_path):
            self.status = "error"
            self.status_message = f"Nessun modello GGUF trovato sul disco ({model_path})."
            logger.error(self.status_message)
            return False

        # Se llama-server è già attivo o in caricamento con QUESTO stesso modello e stesso ctx_size, non riavviare
        if self.proc is not None and self.proc.poll() is None:
            same_path = self.current_model_info and self.current_model_info.get("path") == model_path
            same_ctx = abs(int(self.current_model_info.get("ctx_size") or 0) - ctx_size) <= 256 if self.current_model_info else False
            if same_path and same_ctx:
                if self.check_health():
                    self.status = "ready"
                    self.status_message = "Pronto su GPU"
                    return True
                if self.status == "loading":
                    logger.info(f"Modello {model_path} ancora in fase di caricamento. Riutilizzo istanza in corso senza interrompere.")
                    return True

        # Riaggancia un llama-server già caldo in ascolto (es. dopo riavvio uvicorn) se serve stesso modello e ctx adeguato
        if self.proc is None:
            norm_target = os.path.normcase(os.path.abspath(model_path))
            for probe_port in range(8080, 8090):
                try:
                    with httpx.Client(timeout=0.8) as client:
                        hr = client.get(f"http://127.0.0.1:{probe_port}/health")
                        if hr.status_code != 200 or hr.json().get("status") != "ok":
                            continue
                        mr = client.get(f"http://127.0.0.1:{probe_port}/v1/models")
                        if mr.status_code != 200:
                            continue
                        mdata = mr.json().get("data", [])
                        if mdata and mdata[0].get("owned_by") == "llamacpp":
                            loaded_id = mdata[0].get("id") or ""
                            loaded_ctx = int(mdata[0].get("meta", {}).get("n_ctx") or 0)
                            ctx_ok = loaded_ctx == 0 or abs(loaded_ctx - ctx_size) <= 256
                            if (os.path.normcase(os.path.abspath(loaded_id)) == norm_target or Path(loaded_id).name == Path(model_path).name) and ctx_ok:
                                effective_ctx = loaded_ctx or ctx_size
                                self.port = probe_port
                                self.server_url = f"http://127.0.0.1:{probe_port}"
                                self.status = "ready"
                                self.status_message = "Pronto su GPU (riagganciato)"
                                self.current_model_info = {
                                    "name": Path(model_path).stem,
                                    "path": str(model_path),
                                    "mmproj": str(mmproj_path) if mmproj_path else None,
                                    "ctx_size": effective_ctx,
                                    "n_gpu_layers": n_gpu_layers,
                                    "started_at": time.time(),
                                }
                                logger.info(f"Riagganciato llama-server già attivo su {self.server_url} per {Path(model_path).name} (ctx={effective_ctx})")
                                return True
                except Exception:
                    continue

        # Stop pulito di eventuali istanze precedenti solo se cambia modello o il processo precedente è morto
        try:
            from vision_sidecar import stop_vision_sidecar
            stop_vision_sidecar()
        except Exception:
            pass
        self.stop_model()

        # Seleziona una porta sicuramente libera (evita conflitti con altri server su 8080)
        self.port = self._find_available_port(8080)
        self.server_url = f"http://127.0.0.1:{self.port}"
        if self.port != 8080:
            logger.info(f"Porta 8080 occupata da altro servizio: llama-server verrà avviato su porta {self.port}.")

        # Rilevamento dinamico strati GPU + PLE Qwen4 + ottimizzazioni hardware/VRAM
        telemetry = self.get_gpu_telemetry()
        free_mb = int(telemetry.get("vram_free_mb") or 32768)
        if telemetry.get("vram_warning"):
            logger.warning(telemetry["vram_warning"])
        supported_flags = self._get_supported_flags(llama_bin)
        layout_info = self._inspect_gguf_ple_layout(str(model_path))
        model_vram_mb = layout_info["vram_model_mb"] or self._estimate_model_bundle_mb(str(model_path))
        mem_args = self._build_memory_offload_args(
            str(model_path),
            model_size_mb=model_vram_mb,
            vram_free_mb=free_mb,
            ctx_size=ctx_size,
            requested_ngl=n_gpu_layers,
            supported_flags=supported_flags,
            shard2_is_ple=bool(layout_info.get("shard2_is_ple")),
        )
        try:
            from database import get_settings
            runtime_cfg = get_settings()
        except Exception:
            runtime_cfg = {}
        runtime_args, runtime_meta = self._build_hardware_runtime_args(
            ctx_size=ctx_size,
            free_mb=free_mb,
            vram_model_mb=model_vram_mb,
            telemetry=telemetry,
            supported_flags=supported_flags,
            layout_info=layout_info,
            settings_dict=runtime_cfg,
        )

        # Preparazione ambiente PATH per garantire il caricamento di ggml-cuda.dll
        env = os.environ.copy()
        bin_dir = str(Path(llama_bin).parent)
        torch_lib = self.get_torch_lib_dir()
        path_prefix = f"{bin_dir};"
        if torch_lib:
            path_prefix += f"{torch_lib};"
        env["PATH"] = path_prefix + env.get("PATH", "")

        cmd = [
            llama_bin,
            "-m", str(model_path),
            *mem_args,
            "-c", str(ctx_size),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            *runtime_args,
        ]

        matched_mmproj = self._find_matching_mmproj(model_path, mmproj_path)
        if matched_mmproj and os.path.isfile(matched_mmproj):
            cmd.extend(["--mmproj", str(matched_mmproj)])
        else:
            cmd.append("--no-mmproj")
        mmproj_path = matched_mmproj

        stem = Path(model_path).stem
        model_name = re.sub(r"-\d{5}-of-\d{5}$", "", stem, flags=re.IGNORECASE)

        self.status = "loading"
        gpu_name = telemetry.get("name", "GPU Server")
        self.status_message = f"Caricamento {model_name} in memoria ({gpu_name})..."
        self.current_model_info = {
            "name": model_name,
            "path": str(model_path),
            "mmproj": str(mmproj_path) if mmproj_path else None,
            "ctx_size": ctx_size,
            "n_gpu_layers": n_gpu_layers,
            "started_at": time.time(),
            "runtime_profile": runtime_meta,
            "vram_warning": telemetry.get("vram_warning") or "",
        }
        self.active_log = []

        logger.info(f"Avvio llama-server con comando: {' '.join(cmd)}")

        creation_flags = 0
        if sys.platform == "win32":
            creation_flags = subprocess.CREATE_NO_WINDOW

        try:
            self.proc = subprocess.Popen(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                creationflags=creation_flags
            )
        except Exception as e:
            self.status = "error"
            self.status_message = f"Impossibile avviare il processo: {e}"
            logger.error(self.status_message)
            return False

        # Thread per leggere i log e monitorare la prontezza
        def _read_logs_and_monitor():
            while self.proc and self.proc.poll() is None:
                line = self.proc.stdout.readline()
                if line:
                    stripped = line.strip()
                    self.active_log.append(stripped)
                    if len(self.active_log) > 200:
                        self.active_log.pop(0)
                    if "model loaded" in stripped.lower() or "listening on" in stripped.lower():
                        self.status = "ready"
                        self.status_message = f"Pronto su {gpu_name} 🟢"
                else:
                    time.sleep(0.05)

            # Se il processo termina inaspettatamente
            if self.proc and self.proc.poll() is not None:
                if self.status != "stopped":
                    self.status = "error"
                    self.status_message = f"Processo terminato con codice {self.proc.poll()}"

        def _health_poller():
            # Aspetta fino a 360 secondi (6 min) per modelli grandi 24B/27B caricati da HDD/SATA
            start_t = time.time()
            while time.time() - start_t < 360:
                if self.status == "stopped":
                    return
                if self.check_health():
                    self.status = "ready"
                    self.status_message = f"Pronto su {gpu_name} 🟢"
                    return
                time.sleep(1.0)
            if self.status == "loading":
                self.status = "error"
                self.status_message = "Timeout caricamento modello (360s superati)"

        threading.Thread(target=_read_logs_and_monitor, daemon=True).start()
        threading.Thread(target=_health_poller, daemon=True).start()
        return True

    def check_health(self) -> bool:
        """Verifica se llama-server è pronto e risponde sulla porta configurata."""
        if self.proc is not None and self.proc.poll() is not None:
            return False
        try:
            with httpx.Client(timeout=1.0) as client:
                res = client.get(f"{self.server_url}/health")
                if res.status_code == 200 and res.json().get("status") == "ok":
                    return True
        except Exception:
            pass
        return False

    def stop_model(self):
        """Termina il processo llama-server attivo."""
        self.status = "stopped"
        self.status_message = "Disattivato"
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=3)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        
        # Uccidi eventuali processi orfani (senza toccare il Vision Sidecar su porta 8089)
        if sys.platform == "win32":
            try:
                ps_kill = (
                    f"Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\" | "
                    f"Where-Object {{ $_.CommandLine -notmatch '--port\\s+8089' }} | "
                    f"ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }}"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", ps_kill],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                )
            except Exception:
                pass

    def get_status(self) -> Dict[str, Any]:
        """Restituisce lo stato operativo completo per l'interfaccia utente."""
        telemetry = self.get_gpu_telemetry()
        # Se lo status è ready verifichiamo la salute
        if self.status == "ready" and not self.check_health():
            if self.proc and self.proc.poll() is None:
                self.status = "loading"
                self.status_message = "Inizializzazione VRAM in corso..."
            else:
                self.status = "stopped"
                self.status_message = "Disattivato"

        return {
            "status": self.status,
            "status_message": self.status_message,
            "current_model": self.current_model_info.get("name") if self.current_model_info else None,
            "model_path": self.current_model_info.get("path") if self.current_model_info else None,
            "mmproj_path": self.current_model_info.get("mmproj") if self.current_model_info else None,
            "runtime_profile": self.current_model_info.get("runtime_profile") if self.current_model_info else None,
            "gpu": telemetry,
            "logs_tail": self.active_log[-10:] if self.active_log else []
        }

# Istanza globale singleton
llama_manager = LlamaServerManager()
