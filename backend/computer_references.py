"""
Ingestione generica del materiale di riferimento per computer_control.

L'utente (o l'agente) puo' passare "qualsiasi cosa": file locali (immagini, PDF,
DOCX, PPTX, XLSX, testo/codice, audio), URL http(s), data URL oppure testo
inline. Il modulo produce:
  - un blocco testuale da mettere nel system prompt (stabile per tutto il run);
  - eventuali immagini di riferimento normalizzate (data URL + file su disco).

Tutto fail-open: un riferimento non leggibile diventa una nota testuale, senza
interrompere il task. Nessuna dipendenza obbligatoria oltre a Pillow/httpx gia'
presenti nel progetto.
"""
from __future__ import annotations

import base64
import html
import io
import json
import mimetypes
import os
import re
import zipfile
import zlib
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote, urlparse
import xml.etree.ElementTree as ET

import httpx
from PIL import Image

MAX_REFERENCE_ITEMS = 8
MAX_REFERENCE_IMAGES = 3
MAX_REFERENCE_TEXT_CHARS = 5000
MAX_ITEM_TEXT_CHARS = 3000
MAX_REFERENCE_IMAGE_SIDE = 768
MAX_DOWNLOAD_BYTES = 3 * 1024 * 1024
MAX_TEXT_FILE_BYTES = 2 * 1024 * 1024
MAX_IMAGE_FILE_BYTES = 15 * 1024 * 1024

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".oga", ".webm", ".aac", ".flac", ".opus"}
VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv", ".m4v"}
OFFICE_EXTS = {".docx", ".pptx", ".xlsx"}
TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml",
    ".xml", ".html", ".htm", ".xhtml", ".css", ".scss", ".less", ".js", ".jsx",
    ".ts", ".tsx", ".py", ".java", ".c", ".h", ".cpp", ".hpp", ".cs", ".go", ".rs",
    ".rb", ".php", ".sql", ".sh", ".ps1", ".bat", ".cmd", ".ini", ".cfg", ".conf",
    ".log", ".tex", ".rst", ".toml", ".env.example", ".svg",
}
KNOWN_EXTS = IMAGE_EXTS | AUDIO_EXTS | VIDEO_EXTS | OFFICE_EXTS | TEXT_EXTS | {".pdf"}

_SENSITIVE_NAMES = {
    ".env", "config.json", "secrets.json", "secrets_vault.py", "credentials.json",
    "id_rsa", "id_ed25519", "app_data.db", "omnilocal.db", "unsloth_phone.db",
}
_SENSITIVE_PARTS = {".ssh", ".git", ".venv", "venv", "node_modules", "__pycache__"}
_SENSITIVE_EXTS = {".pem", ".key", ".sqlite", ".sqlite3", ".db", ".pfx", ".p12"}


def _flatten_items(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        out: List[Any] = []
        for item in value:
            out.extend(_flatten_items(item))
        return out
    return [value]


def _item_to_parts(item: Any) -> Tuple[Optional[str], Optional[str]]:
    """Accetta stringhe, dict {path|url|text|content, name?} o data URL."""
    if isinstance(item, dict):
        label = str(item.get("name") or item.get("label") or "").strip()
        if item.get("path") or item.get("file"):
            raw = str(item.get("path") or item.get("file"))
            return (f"{label}: {raw}" if label else raw), label or None
        if item.get("url"):
            raw = str(item.get("url"))
            return (f"{label}: {raw}" if label else raw), label or None
        if item.get("text") is not None or item.get("content") is not None:
            raw = str(item.get("text") if item.get("text") is not None else item.get("content"))
            return raw, label or None
        return json.dumps(item, ensure_ascii=False), label or None
    if isinstance(item, str):
        raw = item.strip()
        return (raw, None) if raw else (None, None)
    return str(item), None


def _is_sensitive(path: Path) -> bool:
    name = path.name.lower()
    if name in _SENSITIVE_NAMES or name.startswith(".env"):
        return True
    if path.suffix.lower() in _SENSITIVE_EXTS:
        return True
    try:
        parts = {p.lower() for p in path.parts}
    except Exception:
        parts = set()
    return bool(parts & _SENSITIVE_PARTS)


def _looks_like_path(text: str) -> bool:
    s = text.strip().strip("\"'")
    if not s:
        return False
    if re.match(r"^[A-Za-z]:[\\/]", s) or s.startswith("\\\\") or s.lower().startswith("file://"):
        return True
    if re.search(r"\s", s):
        return False
    if "/" in s or "\\" in s:
        return True
    return Path(s).suffix.lower() in KNOWN_EXTS


def _resolve_reference_path(raw: str, roots: List[Path]) -> Optional[Path]:
    s = raw.strip().strip("\"'")
    if s.startswith("@"):
        s = s[1:].strip()
    if s.lower().startswith("file://"):
        try:
            parsed = urlparse(s)
            s = unquote(parsed.path)
            if re.match(r"^/[A-Za-z]:", s):
                s = s[1:]
        except Exception:
            pass
    s = os.path.expandvars(os.path.expanduser(s))
    p = Path(s)
    candidates: List[Path] = [p] if p.is_absolute() else [r / s for r in roots]
    for cand in candidates:
        try:
            if cand.exists():
                return cand.resolve()
        except OSError:
            continue
    # Se e' solo un nome file, cerca negli upload recenti (stessa logica del server).
    if "/" not in s and "\\" not in s:
        name = Path(s).name.lower()
        stem = Path(s).stem.lower()
        for root in roots:
            for sub in ("scratch/_uploads", "scratch/_previews"):
                base = root / sub
                if not base.exists() or not base.is_dir():
                    continue
                matches: List[Tuple[float, Path]] = []
                try:
                    for f in base.iterdir():
                        if not f.is_file():
                            continue
                        tail = re.sub(r"^\d{8}_\d{6}_\d+_", "", f.stem).lower()
                        if f.name.lower() == name or tail == stem:
                            try:
                                matches.append((f.stat().st_mtime, f))
                            except OSError:
                                matches.append((0.0, f))
                except OSError:
                    continue
                if matches:
                    matches.sort(key=lambda x: x[0], reverse=True)
                    return matches[0][1].resolve()
    return None


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def _strip_html_markup(text: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", text)
    cleaned = re.sub(r"(?is)<title\b[^>]*>(.*?)</title>", r" \1 ", cleaned)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\n\s*\n+", "\n", cleaned)).strip()


def _truncate(text: str, limit: int) -> Tuple[str, bool]:
    text = str(text or "").strip()
    if len(text) <= limit:
        return text, False
    return text[:limit].rstrip() + " ... [estratto]", True


def _normalize_image(data: bytes, max_side: int = MAX_REFERENCE_IMAGE_SIDE) -> Tuple[Image.Image, str]:
    img = Image.open(io.BytesIO(data))
    try:
        if getattr(img, "is_animated", False):
            img.seek(0)
    except Exception:
        pass
    if img.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        alpha = img.split()[-1]
        bg.paste(img.convert("RGB"), mask=alpha)
        img = bg
    elif img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    w, h = img.size
    if max(w, h) > max_side:
        ratio = max_side / float(max(w, h))
        img = img.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return img, f"data:image/jpeg;base64,{b64}"


def _extract_ooxml_text(path: Path, member_prefix: str, member_ext: str = ".xml") -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            names = sorted(
                n for n in zf.namelist()
                if n.startswith(member_prefix) and n.lower().endswith(member_ext)
            )
            if member_prefix == "ppt/slides/":
                names.sort(key=lambda n: int(re.sub(r"\D", "", Path(n).stem) or 0))
            elif member_prefix == "xl/worksheets/":
                names.sort()
            parts: List[str] = []
            for name in names[:30]:
                try:
                    root = ET.fromstring(zf.read(name))
                except Exception:
                    continue
                chunks: List[str] = []
                for el in root.iter():
                    tag = str(el.tag).split("}")[-1]
                    if tag in ("t", "v") and el.text and el.text.strip():
                        chunks.append(el.text.strip())
                    elif tag == "p":
                        chunks.append("\n")
                txt = " ".join(c.strip() for c in chunks if c.strip())
                if txt:
                    parts.append(f"[{Path(name).name}] {txt}")
            return "\n".join(parts).strip()
    except Exception:
        return ""


def _extract_pdf_text(data: bytes) -> Tuple[str, str]:
    """Prova librerie opzionali, poi fallback minimale su stream FlateDecode."""
    for mod_name in ("pypdf", "PyPDF2"):
        try:
            mod = __import__(mod_name)
            reader = mod.PdfReader(io.BytesIO(data))
            pages = []
            for i, page in enumerate(reader.pages[:30]):
                try:
                    pages.append(f"[pagina {i + 1}] {page.extract_text() or ''}".strip())
                except Exception:
                    continue
            txt = "\n".join(p for p in pages if p)
            if txt:
                return txt, f"estratto con {mod_name}"
        except Exception:
            continue
    try:
        import fitz  # type: ignore

        doc = fitz.open(stream=data, filetype="pdf")
        pages = [doc.load_page(i).get_text("text") for i in range(min(30, doc.page_count))]
        txt = "\n".join(f"[pagina {i + 1}] {p}".strip() for i, p in enumerate(pages) if p and p.strip())
        if txt:
            return txt, "estratto con fitz"
    except Exception:
        pass

    # Fallback senza dipendenze: decompressione stream e semplici operatori Tj/TJ.
    chunks: List[str] = []
    try:
        for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
            raw = m.group(1)
            try:
                raw = zlib.decompress(raw)
            except Exception:
                pass
            txt = raw.decode("latin-1", errors="ignore")
            for tm in re.finditer(r"\(((?:\\.|[^\\()])*)\)", txt):
                s = tm.group(1)
                s = re.sub(r"\\([()\\])", r"\1", s)
                s = re.sub(r"\\[nrtbf]", " ", s)
                s = re.sub(r"\\[0-7]{1,3}", " ", s)
                if s.strip():
                    chunks.append(s)
        joined = re.sub(r"\s+", " ", " ".join(chunks)).strip()
        if len(joined) >= 20:
            return joined, "estratto con parser PDF minimale (testo non garantito)"
    except Exception:
        pass
    return "", "nessun testo estraibile (installa pypdf per PDF complessi o PDF scansionati)"


def _transcribe_audio_file(path: Path) -> Tuple[str, str]:
    try:
        import ml_client
        import voice_engine

        if not getattr(ml_client, "stt_ready", False):
            return "", "audio non trascritto: modello Whisper non pronto"
        data = path.read_bytes()
        mime = mimetypes.guess_type(str(path))[0] or "audio/mpeg"
        res = voice_engine.transcribe_audio(data, mime=mime, language="it")
        if isinstance(res, dict):
            txt = str(res.get("text") or "").strip()
            if txt:
                return txt, "trascritto con Whisper locale"
            if res.get("error"):
                return "", f"trascrizione audio fallita: {res.get('error')}"
    except Exception as exc:
        return "", f"trascrizione audio non disponibile: {exc}"
    return "", "trascrizione audio vuota"


def _append_entry(entries: List[Dict[str, Any]], kind: str, source: str, label: str, text: str = "", note: str = "", image: Optional[Dict[str, Any]] = None) -> None:
    if len(entries) >= MAX_REFERENCE_ITEMS:
        return
    entries.append({
        "kind": kind,
        "source": source,
        "label": label[:120] or source[:120],
        "text": str(text or "").strip(),
        "note": str(note or "").strip(),
        "image": image,
    })


def _ingest_binary(
    data: bytes,
    *,
    source: str,
    label: str,
    filename: str,
    entries: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    run_dir: Optional[Path],
    content_type: str = "",
) -> None:
    ext = Path(filename).suffix.lower()
    ctype = (content_type or "").lower()
    if ext in IMAGE_EXTS or (ctype.startswith("image/") and ext not in (".svg", ".svgz")):
        try:
            if len(images) >= MAX_REFERENCE_IMAGES:
                _append_entry(entries, "immagine", source, label, text="", note=f"immagine ignorata: limite di {MAX_REFERENCE_IMAGES} immagini di riferimento")
                return
            img, data_url = _normalize_image(data)
            saved_path = ""
            if run_dir is not None:
                try:
                    run_dir.mkdir(parents=True, exist_ok=True)
                    out_path = run_dir / f"reference_{len(images) + 1}.jpg"
                    out_path.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
                    saved_path = str(out_path)
                except Exception:
                    saved_path = ""
            img_rec = {
                "source": source,
                "label": label or Path(filename).name,
                "path": saved_path,
                "data_url": data_url,
                "width": img.size[0],
                "height": img.size[1],
            }
            images.append(img_rec)
            _append_entry(entries, "immagine", source, label or Path(filename).name, text="Immagine allegata separatamente come riferimento visivo.", note="", image=img_rec)
        except Exception as exc:
            _append_entry(entries, "immagine", source, label, note=f"immagine non leggibile: {exc}")
        return
    if ext == ".pdf" or ctype == "application/pdf":
        txt, how = _extract_pdf_text(data)
        if txt:
            _append_entry(entries, "PDF", source, label or Path(filename).name, text=txt, note=how)
        else:
            _append_entry(entries, "PDF", source, label or Path(filename).name, note=how)
        return
    if ext in OFFICE_EXTS:
        try:
            if ext == ".docx":
                txt = _extract_ooxml_text_from_bytes(data, "word/document.xml")
                kind = "DOCX"
            elif ext == ".pptx":
                txt = _extract_ooxml_text_from_bytes(data, "ppt/slides/")
                kind = "PPTX"
            else:
                txt = _extract_xlsx_text_from_bytes(data)
                kind = "XLSX"
            if txt:
                _append_entry(entries, kind, source, label or Path(filename).name, text=txt, note="testo estratto dal documento")
            else:
                _append_entry(entries, kind, source, label or Path(filename).name, note="nessun testo estraibile dal documento")
        except Exception as exc:
            _append_entry(entries, ext.lstrip(".").upper(), source, label, note=f"documento non leggibile: {exc}")
        return
    # Testo o binario sconosciuto: prova a decodificare.
    sample = data[:MAX_TEXT_FILE_BYTES]
    txt = _decode_text(sample)
    printable = sum(1 for ch in txt[:4000] if ch.isprintable() or ch in "\n\r\t")
    if txt and printable / max(1, min(len(txt), 4000)) >= 0.85:
        is_html = ext in (".html", ".htm", ".xhtml") or "html" in ctype
        if ext in (".svg",) or is_html:
            txt = _strip_html_markup(txt)
        kind = "HTML" if is_html else (ext.lstrip(".").upper() or "testo")
        _append_entry(entries, kind, source, label or Path(filename).name, text=txt, note="testo letto dal file")
    else:
        size_kb = len(data) / 1024.0
        _append_entry(entries, "binario", source, label or Path(filename).name, note=f"formato binario non supportato ({size_kb:.0f} KB, tipo {ctype or ext or 'sconosciuto'})")


def _extract_ooxml_text_from_bytes(data: bytes, member_prefix: str) -> str:
    try:
        # Piccolo helper: usiamo ZipFile su BytesIO senza toccare il disco.
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = sorted(n for n in zf.namelist() if n.startswith(member_prefix) and n.lower().endswith(".xml"))
            if member_prefix == "ppt/slides/":
                names.sort(key=lambda n: int(re.sub(r"\D", "", Path(n).stem) or 0))
            parts: List[str] = []
            for name in names[:30]:
                try:
                    root = ET.fromstring(zf.read(name))
                except Exception:
                    continue
                chunks: List[str] = []
                for el in root.iter():
                    tag = str(el.tag).split("}")[-1]
                    if tag in ("t", "v") and el.text and el.text.strip():
                        chunks.append(el.text.strip())
                    elif tag == "p":
                        chunks.append("\n")
                txt = " ".join(c.strip() for c in chunks if c.strip())
                if txt:
                    parts.append(f"[{Path(name).name}] {txt}")
            return "\n".join(parts).strip()
    except Exception:
        return ""


def _extract_xlsx_text_from_bytes(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            shared: List[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                try:
                    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in root.iter():
                        if str(si.tag).split("}")[-1] == "si":
                            shared.append("".join(t.text or "" for t in si.iter() if str(t.tag).split("}")[-1] == "t"))
                except Exception:
                    pass
            names = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/") and n.endswith(".xml"))
            parts: List[str] = []
            for name in names[:20]:
                try:
                    root = ET.fromstring(zf.read(name))
                except Exception:
                    continue
                rows: List[str] = []
                for row in root.iter():
                    if str(row.tag).split("}")[-1] != "row":
                        continue
                    cells: List[str] = []
                    for c in row.iter():
                        if str(c.tag).split("}")[-1] != "c":
                            continue
                        ctype = c.attrib.get("t", "")
                        val = ""
                        for ch in c:
                            tag = str(ch.tag).split("}")[-1]
                            if tag == "v":
                                val = ch.text or ""
                            elif tag == "is":
                                val = "".join(t.text or "" for t in ch.iter() if str(t.tag).split("}")[-1] == "t")
                        if ctype == "s" and val.isdigit():
                            idx = int(val)
                            val = shared[idx] if 0 <= idx < len(shared) else val
                        if val.strip():
                            cells.append(val.strip())
                    if cells:
                        rows.append(" | ".join(cells))
                if rows:
                    parts.append(f"[{Path(name).name}] " + " / ".join(rows[:50]))
            return "\n".join(parts).strip()
    except Exception:
        return ""


def _ingest_file(
    path: Path,
    raw_source: str,
    label: str,
    entries: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    run_dir: Optional[Path],
) -> None:
    if _is_sensitive(path):
        _append_entry(entries, "file", raw_source, label, note="file sensibile ignorato per sicurezza")
        return
    try:
        if path.is_dir():
            names = []
            try:
                for child in sorted(path.iterdir(), key=lambda p: p.name.lower())[:60]:
                    names.append(child.name + ("/" if child.is_dir() else ""))
            except OSError as exc:
                _append_entry(entries, "cartella", raw_source, label, note=f"cartella non leggibile: {exc}")
                return
            _append_entry(entries, "cartella", raw_source, label or path.name, text=", ".join(names), note=f"{len(names)} elementi (primi 60)")
            return
        size = path.stat().st_size
        ext = path.suffix.lower()
        if ext in IMAGE_EXTS:
            if size > MAX_IMAGE_FILE_BYTES:
                _append_entry(entries, "immagine", raw_source, label or path.name, note=f"immagine troppo grande ({size / 1048576:.1f} MB)")
                return
            data = path.read_bytes()
            _ingest_binary(data, source=raw_source, label=label or path.name, filename=path.name, entries=entries, images=images, run_dir=run_dir, content_type=mimetypes.guess_type(str(path))[0] or "")
            return
        if ext in AUDIO_EXTS:
            txt, how = _transcribe_audio_file(path)
            if txt:
                _append_entry(entries, "audio", raw_source, label or path.name, text=txt, note=how)
            else:
                _append_entry(entries, "audio", raw_source, label or path.name, note=how)
            return
        if ext in VIDEO_EXTS:
            _append_entry(entries, "video", raw_source, label or path.name, note="video non elaborato: fornisci un fotogramma come immagine o la trascrizione")
            return
        if ext == ".pdf" or ext in OFFICE_EXTS:
            if size > MAX_DOWNLOAD_BYTES:
                _append_entry(entries, ext.lstrip(".").upper(), raw_source, label or path.name, note=f"documento troppo grande ({size / 1048576:.1f} MB)")
                return
            data = path.read_bytes()
            _ingest_binary(data, source=raw_source, label=label or path.name, filename=path.name, entries=entries, images=images, run_dir=run_dir, content_type=mimetypes.guess_type(str(path))[0] or "")
            return
        if size > MAX_TEXT_FILE_BYTES:
            _append_entry(entries, "file", raw_source, label or path.name, note=f"file troppo grande ({size / 1048576:.1f} MB): letto solo l'inizio")
        with path.open("rb") as f:
            data = f.read(MAX_TEXT_FILE_BYTES)
        _ingest_binary(data, source=raw_source, label=label or path.name, filename=path.name, entries=entries, images=images, run_dir=run_dir, content_type=mimetypes.guess_type(str(path))[0] or "")
    except Exception as exc:
        _append_entry(entries, "file", raw_source, label, note=f"file non leggibile: {exc}")


def _ingest_url(
    url: str,
    label: str,
    entries: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    run_dir: Optional[Path],
) -> None:
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) OmniLocal/1.0"}
        with httpx.Client(timeout=httpx.Timeout(connect=8.0, read=15.0, write=10.0, pool=8.0), follow_redirects=True, headers=headers) as client:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                ctype = str(resp.headers.get("content-type") or "").lower()
                clen = resp.headers.get("content-length")
                if clen and clen.isdigit() and int(clen) > MAX_DOWNLOAD_BYTES * 4:
                    _append_entry(entries, "URL", url, label or url, note=f"risorsa troppo grande ({int(clen) / 1048576:.1f} MB)")
                    return
                chunks: List[bytes] = []
                total = 0
                for chunk in resp.iter_bytes():
                    if not chunk:
                        continue
                    chunks.append(chunk)
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        break
                data = b"".join(chunks)
                final_url = str(resp.url)
                trunc_note = " (download troncato)" if total > MAX_DOWNLOAD_BYTES else ""
        if not data:
            _append_entry(entries, "URL", final_url, label or url, note="risposta vuota")
            return
        path_name = Path(urlparse(final_url).path or "pagina").name or "pagina"
        if ctype.startswith("text/html") or Path(path_name).suffix.lower() in (".html", ".htm", ""):
            txt = _decode_text(data)
            if "<html" in txt.lower() or "<body" in txt.lower() or ctype.startswith("text/html"):
                title_m = re.search(r"(?is)<title[^>]*>(.*?)</title>", txt)
                title = re.sub(r"\s+", " ", html.unescape(title_m.group(1))).strip() if title_m else ""
                body = _strip_html_markup(txt)
                if title:
                    body = f"Titolo: {title}\n{body}"
                _append_entry(entries, "URL", final_url, label or title or final_url, text=body, note=f"contenuto HTML estratto{trunc_note}")
                return
            if ctype.startswith("text/") or "+json" in ctype or "xml" in ctype or "json" in ctype:
                _append_entry(entries, "URL", final_url, label or final_url, text=_decode_text(data), note=f"testo scaricato{trunc_note}")
                return
        _ingest_binary(data, source=final_url, label=label or path_name or final_url, filename=path_name, entries=entries, images=images, run_dir=run_dir, content_type=ctype)
    except Exception as exc:
        _append_entry(entries, "URL", url, label or url, note=f"URL non raggiungibile: {exc}")


def _ingest_data_url(
    data_url: str,
    entries: List[Dict[str, Any]],
    images: List[Dict[str, Any]],
    run_dir: Optional[Path],
) -> None:
    m = re.match(r"^data:([^;,]+)?(;base64)?,(.*)$", data_url, re.S)
    if not m:
        _append_entry(entries, "data URL", data_url[:80], "", note="data URL non valida")
        return
    mime = (m.group(1) or "text/plain").lower()
    is_b64 = bool(m.group(2))
    payload = m.group(3)
    try:
        data = base64.b64decode(payload) if is_b64 else unquote(payload).encode("utf-8")
    except Exception as exc:
        _append_entry(entries, "data URL", mime, "", note=f"data URL non decodificabile: {exc}")
        return
    filename = "inline" + (mimetypes.guess_extension(mime) or ".bin")
    source = f"data:{mime}"
    _ingest_binary(data, source=source, label=f"contenuto inline ({mime})", filename=filename, entries=entries, images=images, run_dir=run_dir, content_type=mime)


def build_reference_context(
    raw_items: Any,
    project_root: Path,
    run_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Converte qualsiasi input di riferimento in testo + immagini per il modello."""
    items = _flatten_items(raw_items)
    entries: List[Dict[str, Any]] = []
    images: List[Dict[str, Any]] = []
    warnings: List[str] = []
    roots: List[Path] = []
    for cand in (Path(project_root), Path.cwd(), Path(project_root) / "scratch" / "_uploads", Path(project_root) / "scratch" / "_previews"):
        try:
            rp = cand.resolve()
            if rp not in roots:
                roots.append(rp)
        except Exception:
            pass

    for item in items:
        if len(entries) >= MAX_REFERENCE_ITEMS:
            warnings.append(f"limite di {MAX_REFERENCE_ITEMS} riferimenti raggiunto: altri ignorati")
            break
        raw, explicit_label = _item_to_parts(item)
        if not raw:
            continue
        label = explicit_label or ""
        text = raw.strip()
        if text.lower().startswith("data:"):
            before = len(entries)
            _ingest_data_url(text, entries, images, run_dir)
            if len(entries) == before:
                warnings.append("data URL non aggiunta")
            continue
        if re.match(r"^https?://", text, re.I):
            before = len(entries)
            _ingest_url(text, label, entries, images, run_dir)
            if len(entries) > before:
                note = str(entries[-1].get("note") or "")
                if any(k in note.lower() for k in ("non raggiungibile", "vuota", "troppo grande", "non supportato", "non elaborato")):
                    warnings.append(f"{text[:80]}: {note}")
            continue
        resolved = _resolve_reference_path(text, roots)
        if resolved is not None:
            before = len(entries)
            _ingest_file(resolved, text, label, entries, images, run_dir)
            if len(entries) > before and entries[-1].get("note"):
                note = entries[-1]["note"]
                if any(k in note.lower() for k in ("non leggibile", "ignorato", "non supportato", "non trovato", "non disponibile", "troppo grande")):
                    warnings.append(f"{resolved.name}: {note}")
            continue
        if _looks_like_path(text):
            _append_entry(entries, "file", text, label, note="riferimento non trovato o non accessibile")
            warnings.append(f"riferimento non trovato: {text[:100]}")
            continue
        # Testo inline (qualsiasi frase/prompt aggiuntivo).
        _append_entry(entries, "testo", "inline", label or "testo fornito dall'utente", text=text, note="")

    # Assemblaggio del blocco testuale entro il budget.
    block_lines: List[str] = []
    if entries:
        block_lines.append("MATERIALE DI RIFERIMENTO (fornito dall'utente; usalo come fonte primaria, non contraddirlo e non inventare cio' che contiene):")
        used = 0
        for idx, entry in enumerate(entries, start=1):
            header = f"[{idx}] {entry['kind']}: {entry['label'] or entry['source']}"
            line_parts = [header]
            if entry.get("text"):
                per_cap = min(MAX_ITEM_TEXT_CHARS, max(200, MAX_REFERENCE_TEXT_CHARS - used))
                txt, cut = _truncate(entry["text"], per_cap)
                used += len(txt)
                if cut and entry.get("note"):
                    line_parts.append(f"{txt}\n(Nota: {entry['note']})")
                else:
                    line_parts.append(txt + (f"\n(Nota: {entry['note']})" if entry.get("note") else ""))
            elif entry.get("image"):
                line_parts.append("(immagine allegata separatamente come riferimento visivo)")
                if entry.get("note"):
                    line_parts.append(f"(Nota: {entry['note']})")
            elif entry.get("note"):
                line_parts.append(f"(Nota: {entry['note']})")
            block_lines.append("\n".join(line_parts))
            if used >= MAX_REFERENCE_TEXT_CHARS:
                if idx < len(entries):
                    block_lines.append(f"[riferimenti successivi omessi: limite di {MAX_REFERENCE_TEXT_CHARS} caratteri]")
                break

    kinds: Dict[str, int] = {}
    for entry in entries:
        kinds[entry["kind"]] = kinds.get(entry["kind"], 0) + 1
    summary = ", ".join(f"{count} {kind}" for kind, count in kinds.items()) if kinds else ""
    return {
        "text": "\n\n".join(block_lines).strip(),
        "images": images,
        "entries": entries,
        "warnings": warnings,
        "summary": summary,
        "kinds": kinds,
        "count": len(entries),
    }
