"""App Factory: crea e aggiorna piccole app web sotto `programs/<slug>/`.

Le app sono statiche (HTML/CSS/JS) e vengono servite da OmniLocal su
`/apps/<slug>/` senza bisogno di build o riavvio. Lo stato condiviso viaggia
sulle API `/api/apps/<slug>/state`, cosi' l'agente e l'app vedono gli stessi dati.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from features.programs import repository as programs_repo
from features.programs import service as programs_service

from . import service as apps_service

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS_ROOT = (ROOT / "programs").resolve()
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
MAX_FILES_PER_WRITE = 30
MAX_FILE_BYTES = 1_000_000
MAX_TOTAL_BYTES = 5_000_000
PROTECTED_FILES = {"app.json"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def slugify(value: str) -> str:
    raw = (value or "").strip().lower()
    raw = raw.replace("à", "a").replace("è", "e").replace("é", "e").replace("ì", "i").replace("ò", "o").replace("ù", "u")
    slug = re.sub(r"[^a-z0-9]+", "-", raw).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:40].strip("-")
    if len(slug) < 2:
        slug = f"app-{uuid.uuid4().hex[:6]}"
    return slug


def _check_slug(slug: str) -> str:
    slug = (slug or "").strip().lower()
    if not SLUG_RE.match(slug):
        raise ValueError("Slug app non valido: usa 2-40 caratteri tra a-z, 0-9 e trattino")
    return slug


def app_dir(slug: str) -> Path:
    slug = _check_slug(slug)
    directory = (PROGRAMS_ROOT / slug).resolve()
    try:
        directory.relative_to(PROGRAMS_ROOT)
    except ValueError:
        raise ValueError("Percorso app non valido")
    return directory


def _program_id(slug: str, owner_id: str) -> str:
    owner_id = apps_service.validate_owner_id(owner_id)
    pid = f"app-{slug}"
    if owner_id and owner_id != "default":
        pid = f"{pid}--{owner_id[:32]}"
    return pid


def _write_safe(directory: Path, rel_path: str, content: str) -> Path:
    rel = str(rel_path or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or ":" in rel:
        raise ValueError(f"Percorso file non valido: {rel_path!r}")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if any(p == ".." or p.startswith(".") for p in parts):
        raise ValueError(f"Percorso file non consentito: {rel_path!r}")
    if "/".join(parts) in PROTECTED_FILES:
        raise ValueError("Il manifest app.json è gestito da OmniLocal")
    target = (directory / Path(*parts)).resolve()
    try:
        target.relative_to(directory.resolve())
    except ValueError:
        raise ValueError("Il file deve restare dentro la cartella dell'app")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target


_OMNILOCAL_JS = """// Helper stato condiviso OmniLocal (generato da App Factory).
(function () {
  const _m = (location.pathname || '').match(/^\\/apps\\/([^/]+)/);
  const appId = (document.body && document.body.dataset && document.body.dataset.appId) || (_m ? decodeURIComponent(_m[1]) : '');
  const owner = new URLSearchParams(location.search).get('owner_id') || 'default';
  const base = '/api/apps/' + encodeURIComponent(appId) + '/state?owner_id=' + encodeURIComponent(owner);
  (function bootstrapHashToken() {
    try {
      const h = (location.hash || '').replace(/^#/, '');
      if (!h) return;
      const hp = new URLSearchParams(h);
      const ht = hp.get('token');
      if (ht) {
        localStorage.setItem('omnilocal_api_token', ht);
        hp.delete('token');
        const rest = hp.toString();
        history.replaceState(null, '', location.pathname + location.search + (rest ? '#' + rest : ''));
      }
    } catch (e) {}
  })();
  function token() { try { return localStorage.getItem('omnilocal_api_token') || ''; } catch (e) { return ''; } }
  async function ensureLocalToken() {
    if (location.hostname !== '127.0.0.1' && location.hostname !== 'localhost') return token();
    try {
      const r = await fetch('/api/local-token');
      if (r.ok) {
        const d = await r.json();
        if (d && d.token) {
          try { localStorage.setItem('omnilocal_api_token', d.token); } catch (e) {}
          return d.token;
        }
      }
    } catch (e) {}
    return token();
  }
  function headers(extra, overrideTok) {
    const h = Object.assign({}, extra || {});
    const t = overrideTok !== undefined ? overrideTok : token();
    if (t) h['X-OmniLocal-Token'] = t;
    return h;
  }
  async function apiFetch(url, opts) {
    let tok = token();
    if (!tok) tok = await ensureLocalToken();
    const o1 = Object.assign({}, opts || {}, { headers: headers((opts && opts.headers) || {}, tok) });
    let res = await fetch(url, o1);
    if (res.status === 401) {
      tok = await ensureLocalToken();
      if (tok) {
        const o2 = Object.assign({}, opts || {}, { headers: headers((opts && opts.headers) || {}, tok) });
        res = await fetch(url, o2);
      }
    }
    return res;
  }
  let timer = null;
  let pending = null;
  async function load() {
    const res = await apiFetch(base);
    if (!res.ok) throw new Error('Caricamento stato fallito (' + res.status + ')');
    const data = await res.json();
    if (!data || data.state == null) return {};
    const s = data.state;
    return (s && typeof s === 'object' && s.state && typeof s.state === 'object') ? s.state : s;
  }
  async function saveNow(state) {
    const res = await apiFetch(base, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ state: state || {} }),
    });
    if (!res.ok) throw new Error('Salvataggio stato fallito (' + res.status + ')');
    return res.json();
  }
  function save(state) {
    pending = state;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => { timer = null; const s = pending; pending = null; saveNow(s).catch(console.error); }, 450);
    return Promise.resolve();
  }
  async function flush() {
    if (timer) { clearTimeout(timer); timer = null; }
    if (pending != null) { const s = pending; pending = null; return saveNow(s); }
  }
  window.OmniApp = { appId: appId, owner: owner, load: load, save: save, flush: flush, apiFetch: apiFetch, apiBase: '/api/apps/' + encodeURIComponent(appId) };
})();
"""

_TEMPLATE_INDEX = """<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{{NAME}}</title>
  <link rel="stylesheet" href="./styles.css" />
</head>
<body data-app-id="{{SLUG}}">
  <header class="topbar">
    <div>
      <h1>{{NAME}}</h1>
      <p class="sub">{{DESCRIPTION}}</p>
    </div>
    <span class="badge">Creata con App Factory</span>
  </header>
  <main id="app" class="card">
    <label for="notes">App di esempio: scrivi qui le tue note (salvate in OmniLocal).</label>
    <textarea id="notes" rows="8" placeholder="Scrivi qualcosa..."></textarea>
    <div class="row">
      <button id="save" type="button">Salva</button>
      <span id="status" class="status"></span>
    </div>
  </main>
  <script src="./omnilocal.js"></script>
  <script src="./app.js"></script>
</body>
</html>
"""

_TEMPLATE_CSS = """* { box-sizing: border-box; }
body { margin: 0; padding: 24px; font-family: Inter, system-ui, -apple-system, sans-serif; background: #F5F3EE; color: #1F1D1A; }
.topbar { max-width: 860px; margin: 0 auto 16px; display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
h1 { margin: 0; font-size: 24px; letter-spacing: -0.02em; }
.sub { margin: 4px 0 0; color: #6B665D; font-size: 14px; }
.badge { background: #1F1D1A; color: #F5F3EE; border-radius: 999px; padding: 4px 10px; font-size: 11px; }
.card { max-width: 860px; margin: 0 auto; background: #fff; border: 1px solid #E7E3DA; border-radius: 18px; padding: 18px; }
label { display: block; font-size: 13px; color: #4B4740; margin-bottom: 8px; }
textarea { width: 100%; padding: 12px; border: 1px solid #D9D4C8; border-radius: 12px; font: inherit; resize: vertical; }
.row { display: flex; align-items: center; gap: 10px; margin-top: 12px; }
button { background: #1F1D1A; color: #fff; border: 0; border-radius: 10px; padding: 8px 14px; cursor: pointer; font: inherit; font-size: 13px; }
.status { color: #6B665D; font-size: 12px; }
"""

_TEMPLATE_APP_JS = """// App di esempio generata da App Factory. Sostituisci questo file con la tua logica.
(async function () {
  const notes = document.getElementById('notes');
  const status = document.getElementById('status');
  const saveBtn = document.getElementById('save');
  try {
    const state = await window.OmniApp.load();
    notes.value = state.notes || '';
  } catch (e) { status.textContent = 'Stato non disponibile'; }
  async function persist() {
    try {
      await window.OmniApp.flush();
      await window.OmniApp.save({ notes: notes.value });
      status.textContent = 'Salvato';
    } catch (e) { status.textContent = 'Errore salvataggio'; }
  }
  saveBtn.addEventListener('click', persist);
  window.addEventListener('beforeunload', () => { window.OmniApp.save({ notes: notes.value }); });
})();
"""

_TEMPLATE_README = """# {{NAME}}

{{DESCRIPTION}}

App statica creata con App Factory di OmniLocal:
- URL: `/apps/{{SLUG}}/`
- Stato condiviso: `GET/PUT /api/apps/{{SLUG}}/state?owner_id=default`
- File: `index.html`, `styles.css`, `app.js`, `omnilocal.js`
"""


_TEMPLATE_CHECKLIST_INDEX = """<!doctype html>
<html lang="it">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{{NAME}}</title>
  <link rel="stylesheet" href="./styles.css" />
</head>
<body data-app-id="{{SLUG}}">
  <header class="topbar">
    <div>
      <h1>{{NAME}}</h1>
      <p class="sub">{{DESCRIPTION}}</p>
    </div>
    <span class="badge">App Factory · Checklist</span>
  </header>
  <main id="app" class="card">
    <form id="add-form" class="row" style="margin-top:0;margin-bottom:14px;">
      <input id="new-item" type="text" placeholder="Aggiungi una nuova voce..." style="flex:1;padding:10px 12px;border:1px solid #D9D4C8;border-radius:10px;font:inherit;" />
      <button type="submit">Aggiungi</button>
    </form>
    <ul id="list" style="list-style:none;padding:0;margin:0;display:flex;flex-direction:column;gap:8px;"></ul>
    <div class="row" style="justify-content:space-between;margin-top:14px;">
      <span id="summary" class="status">0 completate</span>
      <span id="status" class="status"></span>
    </div>
  </main>
  <script src="./omnilocal.js"></script>
  <script src="./app.js"></script>
</body>
</html>
"""

_TEMPLATE_CHECKLIST_JS = """(async function () {
  const form = document.getElementById('add-form');
  const input = document.getElementById('new-item');
  const list = document.getElementById('list');
  const summary = document.getElementById('summary');
  const status = document.getElementById('status');
  let items = [];

  function render() {
    list.innerHTML = '';
    const doneCount = items.filter(i => i.done).length;
    summary.textContent = doneCount + ' / ' + items.length + ' completate';
    items.forEach((item, idx) => {
      const li = document.createElement('li');
      li.style.cssText = 'display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid #E7E3DA;border-radius:12px;background:#FBFAF7;';
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = !!item.done;
      cb.addEventListener('change', () => { items[idx].done = cb.checked; persist(); render(); });
      const span = document.createElement('span');
      span.textContent = item.text;
      span.style.cssText = 'flex:1;font-size:14px;' + (item.done ? 'text-decoration:line-through;opacity:0.55;' : '');
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '✕';
      del.style.cssText = 'background:transparent;color:#6B665D;padding:4px 8px;';
      del.addEventListener('click', () => { items.splice(idx, 1); persist(); render(); });
      li.append(cb, span, del);
      list.appendChild(li);
    });
  }

  async function persist() {
    try {
      await window.OmniApp.save({ items });
      status.textContent = 'Salvato';
    } catch (e) { status.textContent = 'Errore salvataggio'; }
  }

  try {
    const state = await window.OmniApp.load();
    if (Array.isArray(state.items)) items = state.items;
  } catch (e) { status.textContent = 'Stato locale pronto'; }
  render();

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const text = (input.value || '').trim();
    if (!text) return;
    items.unshift({ id: Date.now(), text, done: false });
    input.value = '';
    persist();
    render();
  });
})();
"""


def create_app(
    owner_id: str,
    name: str,
    description: str = "",
    slug: Optional[str] = None,
    template: str = "static",
) -> Dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("Il nome dell'app è obbligatorio")
    if len(name) > 80:
        raise ValueError("Nome app troppo lungo (max 80 caratteri)")
    description = (description or "").strip()[:280]
    slug = _check_slug(slug) if slug else slugify(name)
    directory = app_dir(slug)
    if directory.exists() and any(directory.iterdir()):
        raise ValueError(f"Esiste già un'app nella cartella programs/{slug}; scegli un altro slug o scrivi file con program_factory_write_files")
    PROGRAMS_ROOT.mkdir(parents=True, exist_ok=True)
    # Evita slug duplicati a livello di registro programmi.
    pid = _program_id(slug, owner_id)
    if programs_repo.get_program(pid, owner_id):
        raise ValueError(f"Programma {pid} già registrato; scegli un altro slug")
    directory.mkdir(parents=True, exist_ok=True)
    values = {"NAME": name, "DESCRIPTION": description or "App personale creata con App Factory.", "SLUG": slug}
    tpl = (template or "static").strip().lower()
    if tpl == "checklist":
        files = {
            "index.html": _TEMPLATE_CHECKLIST_INDEX,
            "styles.css": _TEMPLATE_CSS,
            "omnilocal.js": _OMNILOCAL_JS,
            "app.js": _TEMPLATE_CHECKLIST_JS,
            "README.md": _TEMPLATE_README,
        }
    else:
        files = {
            "index.html": _TEMPLATE_INDEX,
            "styles.css": _TEMPLATE_CSS,
            "omnilocal.js": _OMNILOCAL_JS,
            "app.js": _TEMPLATE_APP_JS,
            "README.md": _TEMPLATE_README,
        }
    written: List[str] = []
    for rel, text in files.items():
        content = text
        for key, val in values.items():
            content = content.replace("{{" + key + "}}", val)
        _write_safe(directory, rel, content)
        written.append(rel)
    manifest = {
        "id": slug,
        "name": name,
        "description": description,
        "template": template or "static",
        "factory": "omnilocal",
        "created_at": _now_iso(),
    }
    _write_manifest(directory, manifest)
    program = programs_repo.insert_program(owner_id, {
        "id": pid,
        "name": name,
        "description": description or "App creata con App Factory",
        "kind": "webapp",
        "cwd": str(directory),
        "target_tab": slug,
        "target_url": f"/apps/{slug}/",
        "icon": "sparkles",
        "builtin": False,
        "requires_approval": False,
        "enabled": True,
        "last_status": "pronto",
    })
    try:
        from features.programs import service as ps
        out_program = ps.serialize_program(program)
    except Exception:
        out_program = program
    return {
        "ok": True,
        "slug": slug,
        "app_id": pid,
        "directory": str(directory),
        "target_url": f"/apps/{slug}/",
        "files": written,
        "program": out_program,
        "message": "App creata. Ora scrivi i file con program_factory_write_files e poi aprilA da Programmi o /apps/" + slug + "/.",
    }


def _write_manifest(directory: Path, manifest: Dict[str, Any]) -> None:
    (directory / "app.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


_MOJIBAKE_RE = re.compile(r"\ufffd|Ã—|â€”|â€“|Ã¨|Ã |Ã¹|Ã²|Ã¬")


def _inspect_written_files(directory: Path, written: List[str]) -> Dict[str, List[str]]:
    """Assessor deterministico post-scrittura per App Factory:
    verifica sintassi JS (`node --check`), encoding/mojibake e integrita' HTML."""
    import shutil
    import subprocess

    warnings: List[str] = []
    syntax_errors: List[str] = []
    node_bin = shutil.which("node")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    for rel in written:
        fpath = directory / rel
        if not fpath.is_file():
            continue
        try:
            text = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        if _MOJIBAKE_RE.search(text):
            warnings.append(
                f"{rel}: rilevati caratteri UTF-8 corrotti o mojibake (es. U+FFFD / 'Ã—' / 'â€”'). "
                "Riscrivi il file in UTF-8 pulito."
            )

        low = rel.lower()
        if low.endswith((".js", ".mjs")) and node_bin:
            try:
                res = subprocess.run(
                    [node_bin, "--check", str(fpath)],
                    capture_output=True,
                    text=True,
                    timeout=5,
                    creationflags=creationflags,
                )
                if res.returncode != 0:
                    err = (res.stderr or res.stdout or "Errore sintassi JS").strip()[:400]
                    syntax_errors.append(f"{rel}: {err}")
            except Exception:
                pass
        elif low == "index.html":
            if "omnilocal.js" not in text:
                warnings.append("index.html: manca '<script src=\"./omnilocal.js\"></script>' (sync stato rotta).")
            if "data-app-id" not in text:
                warnings.append("index.html: consigliato mantenere data-app-id=\"<slug>\" su <body>.")

    return {"warnings": warnings, "syntax_errors": syntax_errors}


def _bump_index_cache_bust(directory: Path, written: List[str]) -> None:
    """Aggiorna ?v=<ts> su ./app.js e ./styles.css in index.html per evitare cache stale in WebView2/mobile."""
    if not any(w.lower().endswith((".js", ".css", ".mjs")) for w in written):
        return
    index = directory / "index.html"
    if not index.is_file():
        return
    try:
        html = index.read_text(encoding="utf-8", errors="replace")
        ver = str(int(time.time()))
        updated = re.sub(
            r'(\./(?:app|styles|omnilocal)\.(?:js|css))(?:\?v=\d+)?',
            rf"\1?v={ver}",
            html,
        )
        if updated != html:
            index.write_text(updated, encoding="utf-8")
    except Exception:
        pass


def write_files(owner_id: str, slug: str, files: Dict[str, str]) -> Dict[str, Any]:
    slug = _check_slug(slug)
    directory = app_dir(slug)
    if not directory.is_dir():
        raise ValueError(f"App {slug} non trovata. Crea prima l'app con program_factory_create.")
    if not isinstance(files, dict) or not files:
        raise ValueError("Passa un oggetto 'files' con percorsi e contenuti")
    if len(files) > MAX_FILES_PER_WRITE:
        raise ValueError(f"Troppi file in una sola chiamata (max {MAX_FILES_PER_WRITE})")
    validated: List[tuple[str, str]] = []
    total = 0
    for rel, content in files.items():
        if not isinstance(content, str):
            raise ValueError(f"Il contenuto di {rel} deve essere testo")
        data = content.encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            raise ValueError(f"File {rel} troppo grande (max {MAX_FILE_BYTES // 1000} KB)")
        total += len(data)
        validated.append((rel, content))
    if total > MAX_TOTAL_BYTES:
        raise ValueError("Dimensione totale dei file troppo grande")
    written: List[str] = []
    for rel, content in validated:
        _write_safe(directory, rel, content)
        written.append(str(rel).replace("\\", "/"))
    _bump_index_cache_bust(directory, written)
    qa = _inspect_written_files(directory, written)
    # Aggiorna last_status del programma registrato, se esiste.
    pid = _program_id(slug, owner_id)
    try:
        if programs_repo.get_program(pid, owner_id):
            programs_repo.update_program(pid, owner_id, {"last_status": "aggiornato"})
    except Exception:
        pass
    out: Dict[str, Any] = {
        "ok": len(qa["syntax_errors"]) == 0,
        "slug": slug,
        "written": written,
        "target_url": f"/apps/{slug}/",
    }
    if qa["syntax_errors"]:
        out["syntax_errors"] = qa["syntax_errors"]
    if qa["warnings"]:
        out["warnings"] = qa["warnings"]
    return out


def read_file(slug: str, rel_path: str, max_chars: int = 20000) -> Dict[str, Any]:
    slug = _check_slug(slug)
    directory = app_dir(slug)
    rel = str(rel_path or "").replace("\\", "/").strip()
    if not rel or rel.startswith("/") or ".." in rel.split("/"):
        raise ValueError("Percorso file non valido")
    target = (directory / rel).resolve()
    try:
        target.relative_to(directory)
    except ValueError:
        raise ValueError("Percorso file non valido")
    if not target.is_file():
        raise ValueError("File non trovato")
    text = target.read_text(encoding="utf-8", errors="replace")[: max(100, min(int(max_chars or 20000), 100000))]
    return {"ok": True, "slug": slug, "path": rel, "content": text}


def app_root_for(slug: str) -> Optional[Path]:
    """Cartella pubblica da servire per /apps/<slug>/ (dist per app Vite, altrimenti sorgente statica)."""
    try:
        slug = _check_slug(slug)
    except ValueError:
        return None
    directory = app_dir(slug)
    if not directory.is_dir():
        return None
    dist = directory / "dist"
    if dist.is_dir() and (dist / "index.html").is_file():
        return dist
    # Un'app con package.json (es. Vite/React) non può essere servita dai sorgenti grezzi.
    if (directory / "package.json").is_file():
        return None
    if (directory / "index.html").is_file():
        return directory
    return None


def list_generated(owner_id: str = "default") -> List[Dict[str, Any]]:
    """App web registrate che puntano a cartelle dentro programs/."""
    owner_id = apps_service.validate_owner_id(owner_id)
    out: List[Dict[str, Any]] = []
    for prog in programs_service.list_programs(owner_id):
        if prog.get("kind") != "webapp":
            continue
        cwd = str(prog.get("cwd") or "")
        if not cwd:
            continue
        try:
            Path(cwd).resolve().relative_to(PROGRAMS_ROOT)
        except Exception:
            continue
        out.append(prog)
    return out
