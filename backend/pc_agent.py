import os
import re
import json
import time
import asyncio
import fnmatch
import subprocess
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

import httpx

import search as web_search_mod

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_CWD = PROJECT_ROOT

MAX_AGENT_STEPS = 10
MAX_OUTPUT_CHARS = 14000
DEFAULT_CMD_TIMEOUT = 30
MAX_CMD_TIMEOUT = 90

SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    ".gradle",
    ".idea",
}

DANGEROUS_CMD_PATTERNS = [
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\bbcdedit\b",
    r"\bshutdown\s+/[sr]",
    r"\brestart-computer\b",
    r"\bstop-computer\b",
    r"\brm\s+-rf\s+/(\s|$|\*)",
    r"\b(rd|rmdir)\s+/s\s+/q\s+[a-z]:\\",
    r"\bdel\s+/[fqsa\s]*[a-z]:\\",
    r"\bremove-item\b.*-recurse.*[a-z]:\\(windows|program files|users)?\b['\"]?\s*$",
    r"\bcipher\s+/w:",
]


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit - 250]
    return f"{head}\n... [TRUNCATED: {len(text) - len(head)} chars omitted]"


def _resolve_path(raw_path: str, base_dir: Path = DEFAULT_CWD) -> Path:
    cleaned = (raw_path or ".").strip().strip('"').strip("'")
    p = Path(cleaned)
    if not p.is_absolute():
        p = base_dir / p
    return p.resolve()


def _is_protected_system_path(path: Path) -> bool:
    norm = str(path).lower().replace("/", "\\")
    return norm.startswith("c:\\windows\\") or norm == "c:\\windows"


def _is_dangerous_command(cmd: str) -> Optional[str]:
    lower = cmd.lower()
    for pat in DANGEROUS_CMD_PATTERNS:
        if re.search(pat, lower):
            return f"Blocked dangerous command pattern matching `{pat}`"
    return None


def _run_powershell_sync(command: str, cwd: Path, timeout_sec: int) -> Dict[str, Any]:
    timeout = max(1, min(int(timeout_sec or DEFAULT_CMD_TIMEOUT), MAX_CMD_TIMEOUT))
    wrapped = (
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "$OutputEncoding = [System.Text.Encoding]::UTF8; "
        f"{command}"
    )
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", wrapped],
        cwd=str(cwd if cwd.exists() else DEFAULT_CWD),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return {
        "exit_code": proc.returncode,
        "stdout": _truncate((proc.stdout or "").strip(), MAX_OUTPUT_CHARS // 2),
        "stderr": _truncate((proc.stderr or "").strip(), MAX_OUTPUT_CHARS // 3),
    }


def _tool_list_dir(path: str = ".") -> str:
    target = _resolve_path(path)
    if not target.exists():
        return f"ERROR: Directory not found: {target}"
    if not target.is_dir():
        return f"ERROR: Not a directory: {target}"
    entries: List[str] = []
    try:
        items = sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
        for idx, item in enumerate(items):
            if idx >= 150:
                entries.append(f"... [{len(items) - 150} more entries]")
                break
            if item.is_dir():
                entries.append(f"[DIR]  {item.name}/")
            else:
                try:
                    size = item.stat().st_size
                except OSError:
                    size = 0
                entries.append(f"[FILE] {item.name} ({size} B)")
    except PermissionError:
        return f"ERROR: Permission denied reading {target}"
    return f"Directory: {target}\n" + ("\n".join(entries) if entries else "(empty)")


def _tool_read_file(path: str, start_line: int = 1, end_line: int = 200) -> str:
    target = _resolve_path(path)
    if not target.exists():
        return f"ERROR: File not found: {target}"
    if not target.is_file():
        return f"ERROR: Not a regular file: {target}"
    start = max(1, int(start_line or 1))
    end = max(start, min(int(end_line or (start + 199)), start + 249))
    try:
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception as exc:
        return f"ERROR reading {target}: {exc}"

    total = len(lines)
    if total == 0:
        return f"File: {target} (0 lines, empty)"
    slice_lines = lines[start - 1 : end]
    formatted = [f"L{start + i}: {line.rstrip()}" for i, line in enumerate(slice_lines)]
    header = f"File: {target} (lines {start}-{min(end, total)} of {total})"
    return _truncate(header + "\n" + "\n".join(formatted))


def _tool_grep_search(pattern: str, path: str = ".", glob: str = "*", max_results: int = 40) -> str:
    root = _resolve_path(path)
    if not root.exists():
        return f"ERROR: Path not found: {root}"
    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:
        regex = re.compile(re.escape(pattern), re.IGNORECASE)

    cap = max(1, min(int(max_results or 40), 100))
    matches: List[str] = []

    files_to_scan: List[Path] = []
    if root.is_file():
        files_to_scan.append(root)
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
            for fname in filenames:
                if glob and glob != "*" and not fnmatch.fnmatch(fname, glob):
                    continue
                fpath = Path(dirpath) / fname
                try:
                    if fpath.stat().st_size > 1_500_000:
                        continue
                except OSError:
                    continue
                files_to_scan.append(fpath)
                if len(files_to_scan) >= 2500:
                    break
            if len(files_to_scan) >= 2500:
                break

    for fpath in files_to_scan:
        try:
            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                for lineno, line in enumerate(f, start=1):
                    if regex.search(line):
                        rel = os.path.relpath(fpath, root) if root.is_dir() else fpath.name
                        matches.append(f"{rel}:{lineno}: {line.strip()[:220]}")
                        if len(matches) >= cap:
                            return _truncate(
                                f"Matches ({len(matches)}, limit reached) in {root}:\n" + "\n".join(matches)
                            )
        except OSError:
            continue

    if not matches:
        return f"No matches found for `{pattern}` in {root}."
    return _truncate(f"Matches ({len(matches)}) in {root}:\n" + "\n".join(matches))


def _tool_write_file(path: str, content: str) -> str:
    target = _resolve_path(path)
    if _is_protected_system_path(target):
        return f"ERROR: Refusing write to protected system path: {target}"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        action = "Overwrote" if existed else "Created"
        return f"{action} {target} ({len(content)} chars, {content.count(chr(10)) + 1} lines)."
    except Exception as exc:
        return f"ERROR writing {target}: {exc}"


def _tool_edit_file(path: str, target_text: str, replacement: str) -> str:
    target = _resolve_path(path)
    if _is_protected_system_path(target):
        return f"ERROR: Refusing edit on protected system path: {target}"
    if not target.exists() or not target.is_file():
        return f"ERROR: File not found: {target}"
    try:
        original = target.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:
        return f"ERROR reading {target}: {exc}"

    count = original.count(target_text)
    if count == 0:
        return f"ERROR: Target text not found in {target}. Verify exact lines with read_file first."
    if count > 1:
        return f"ERROR: Target text matched {count} times in {target}. Provide more surrounding context so it matches once."

    updated = original.replace(target_text, replacement, 1)
    try:
        target.write_text(updated, encoding="utf-8", newline="\n")
        return f"Updated {target} (1 replacement applied cleanly)."
    except Exception as exc:
        return f"ERROR saving {target}: {exc}"


def _tool_run_command(command: str, cwd: str = "", timeout_sec: int = DEFAULT_CMD_TIMEOUT) -> str:
    if not (command or "").strip():
        return "ERROR: Empty command."
    danger = _is_dangerous_command(command)
    if danger:
        return f"ERROR: {danger}"
    work_dir = _resolve_path(cwd) if cwd else DEFAULT_CWD
    try:
        res = _run_powershell_sync(command, work_dir, timeout_sec)
        parts = [f"CWD: {work_dir}", f"Exit Code: {res['exit_code']}"]
        if res["stdout"]:
            parts.append(f"STDOUT:\n{res['stdout']}")
        if res["stderr"]:
            parts.append(f"STDERR:\n{res['stderr']}")
        return "\n".join(parts)
    except subprocess.TimeoutExpired:
        return f"ERROR: Command timed out after {timeout_sec}s."
    except Exception as exc:
        return f"ERROR executing command: {exc}"


def _tool_network_security_audit() -> str:
    """Esegue un audit di sicurezza non-invasivo su porte locali, firewall, Tailscale e configurazione OmniLocal."""
    findings: List[str] = []
    report_sections: List[str] = []

    ps_script = r"""
$conns = Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess |
    Sort-Object LocalPort -Unique
$procs = @{}
Get-Process -ErrorAction SilentlyContinue | ForEach-Object { $procs[$_.Id] = $_.ProcessName }
$rows = foreach ($c in $conns) {
    $pname = if ($procs.ContainsKey($c.OwningProcess)) { $procs[$c.OwningProcess] } else { "PID:$($c.OwningProcess)" }
    "$($c.LocalAddress):$($c.LocalPort) -> $pname (PID $($c.OwningProcess))"
}
"=== LISTENING PORTS ==="
$rows -join "`n"
"=== INTERFACES ==="
(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -ne '127.0.0.1' -and $_.IPAddress -notlike '169.254.*' } |
    ForEach-Object { "$($_.InterfaceAlias): $($_.IPAddress)/$($_.PrefixLength)" }) -join "`n"
"=== FIREWALL PROFILES ==="
(netsh advfirewall show allprofiles state) -join "`n"
"""
    try:
        ps_res = _run_powershell_sync(ps_script, DEFAULT_CWD, 15)
        raw_out = ps_res.get("stdout", "")
        report_sections.append(raw_out)

        exposed_ports = []
        for line in raw_out.splitlines():
            if line.startswith("0.0.0.0:") or line.startswith(":::"):
                exposed_ports.append(line.strip())
        if exposed_ports:
            findings.append(
                f"WARN: {len(exposed_ports)} servizi in ascolto su tutte le interfacce (0.0.0.0 / ::): "
                + ", ".join(p.split(" ")[0] for p in exposed_ports[:10])
            )
        if "Stato                                 NON ATTIVO" in raw_out or "State                                 OFF" in raw_out:
            findings.append("CRITICAL: Almeno un profilo di Windows Defender Firewall risulta DISATTIVATO!")
        else:
            findings.append("OK: Windows Firewall attivo sui profili rilevati.")
    except Exception as exc:
        report_sections.append(f"ERROR inspecting Windows sockets/firewall: {exc}")

    # Check Tailscale status & Serve/Funnel exposure
    ts_lines: List[str] = ["=== TAILSCALE ==="]
    try:
        ts_ip = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
        ts_lines.append(f"Tailscale IPv4: {(ts_ip.stdout or ts_ip.stderr).strip()}")
        ts_serve = subprocess.run(["tailscale", "serve", "status"], capture_output=True, text=True, timeout=5)
        serve_out = (ts_serve.stdout or ts_serve.stderr or "").strip()
        ts_lines.append(f"Tailscale Serve:\n{serve_out}")
        ts_funnel = subprocess.run(["tailscale", "funnel", "status"], capture_output=True, text=True, timeout=5)
        funnel_out = (ts_funnel.stdout or ts_funnel.stderr or "").strip()
        ts_lines.append(f"Tailscale Funnel:\n{funnel_out}")
        if "Funnel on" in funnel_out or "https://" in funnel_out and "No serve config" not in funnel_out:
            findings.append("CRITICAL: Tailscale Funnel attivo! Controllare servizi esposti su internet pubblico.")
        else:
            findings.append("OK: Tailscale Funnel pubblico disattivo (rete privata VPN).")
    except FileNotFoundError:
        ts_lines.append("Tailscale CLI non installato su PATH.")
    except Exception as exc:
        ts_lines.append(f"Tailscale check error: {exc}")
    report_sections.append("\n".join(ts_lines))

    # Check OmniLocal server auth & role posture
    api_token = os.environ.get("OMNILOCAL_API_TOKEN", "").strip()
    role = os.environ.get("OMNILOCAL_ROLE", "coordinator").strip().lower()
    omni_lines = [
        "=== OMNILOCAL POSTURE ===",
        f"Role: {role}",
        f"OMNILOCAL_API_TOKEN: {'SET (len=' + str(len(api_token)) + ')' if api_token else 'NOT SET (API access open on LAN/Tailscale without bearer token)'}",
        f"PC Agent Mode: {'DISABLED on worker role' if role == 'worker' else 'ENABLED on local coordinator'}",
    ]
    if not api_token:
        findings.append("WARN: OMNILOCAL_API_TOKEN non impostato: chiunque raggiunga la porta 8000 su LAN/Tailscale puo chiamare le API.")
    else:
        findings.append("OK: OMNILOCAL_API_TOKEN configurato per protezione API.")
    report_sections.append("\n".join(omni_lines))

    summary = "=== SECURITY AUDIT SUMMARY ===\n" + "\n".join(f"- {item}" for item in findings)
    return _truncate(summary + "\n\n" + "\n\n".join(report_sections))


async def _tool_web_search(query: str) -> str:
    clean_q = (query or "").strip()
    if not clean_q:
        return "ERROR: Empty search query."
    formatted = await asyncio.to_thread(web_search_mod.search_web, clean_q, 5)
    if not formatted:
        return f"No web results found for: {clean_q}"
    return _truncate(formatted)


AGENT_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and subdirectories in a folder on the host Windows PC.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Absolute path or path relative to OmniLocal project root (default '.').",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a line range from a text or code file on the PC.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path to read."},
                    "start_line": {"type": "integer", "description": "1-based start line (default 1)."},
                    "end_line": {"type": "integer", "description": "1-based inclusive end line (default 200)."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "grep_search",
            "description": "Search for a text or regex pattern across files in a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Regex or text pattern to find."},
                    "path": {"type": "string", "description": "Directory or file path (default '.')."},
                    "glob": {"type": "string", "description": "Optional filename filter e.g. '*.py' or '*.tsx'."},
                    "max_results": {"type": "integer", "description": "Max matches to return (default 40)."},
                },
                "required": ["pattern"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file on the PC with exact content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Destination file path."},
                    "content": {"type": "string", "description": "Full text content to write."},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": "Replace a unique exact block of text inside an existing file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Existing file path."},
                    "target": {"type": "string", "description": "Exact existing text block (must occur once)."},
                    "replacement": {"type": "string", "description": "Replacement text block."},
                },
                "required": ["path", "target", "replacement"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a PowerShell command on the Windows host PC to run scripts, check hardware/processes, git, tests, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "PowerShell command to execute."},
                    "cwd": {"type": "string", "description": "Optional working directory."},
                    "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 30, max 90)."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "network_security_audit",
            "description": "Audit the local PC and network security posture: listening TCP ports, exposed 0.0.0.0 services, Windows Firewall profiles, Tailscale Serve/Funnel exposure, and OmniLocal API token auth.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search public internet websites via DuckDuckGo when up-to-date external information is required.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Concise web search query."}
                },
                "required": ["query"],
            },
        },
    },
]


async def execute_tool(name: str, args: Dict[str, Any]) -> str:
    """Esegue in modo asincrono uno degli strumenti PC Agent e restituisce il risultato testuale."""
    if name == "list_dir":
        return await asyncio.to_thread(_tool_list_dir, str(args.get("path", ".")))
    if name == "read_file":
        return await asyncio.to_thread(
            _tool_read_file,
            str(args.get("path", "")),
            args.get("start_line", 1),
            args.get("end_line", 200),
        )
    if name == "grep_search":
        return await asyncio.to_thread(
            _tool_grep_search,
            str(args.get("pattern", "")),
            str(args.get("path", ".")),
            str(args.get("glob", "*")),
            args.get("max_results", 40),
        )
    if name == "write_file":
        return await asyncio.to_thread(
            _tool_write_file,
            str(args.get("path", "")),
            str(args.get("content", "")),
        )
    if name == "edit_file":
        return await asyncio.to_thread(
            _tool_edit_file,
            str(args.get("path", "")),
            str(args.get("target", "")),
            str(args.get("replacement", "")),
        )
    if name == "run_command":
        return await asyncio.to_thread(
            _tool_run_command,
            str(args.get("command", "")),
            str(args.get("cwd", "")),
            args.get("timeout_sec", DEFAULT_CMD_TIMEOUT),
        )
    if name == "network_security_audit":
        return await asyncio.to_thread(_tool_network_security_audit)
    if name == "web_search":
        return await _tool_web_search(str(args.get("query", "")))
    return f"ERROR: Unknown tool `{name}`."


def _parse_xml_tool_calls(text: str) -> Tuple[List[Dict[str, Any]], str]:
    """Estrae eventuali <tool_call>...</tool_call> XML emessi nel testo da modelli locali GGUF."""
    calls: List[Dict[str, Any]] = []
    pattern = re.compile(r"<tool_call>(.*?)</tool_call>", re.DOTALL)
    for idx, match in enumerate(pattern.finditer(text)):
        block = match.group(1).strip()
        fn_match = re.search(r"<function=([^>\s]+)\s*>(.*?)(?:</function>|$)", block, re.DOTALL)
        if fn_match:
            fn_name = fn_match.group(1).strip()
            body = fn_match.group(2)
            params: Dict[str, Any] = {}
            for pm in re.finditer(r"<parameter=([^>\s]+)\s*>(.*?)</parameter>", body, re.DOTALL):
                params[pm.group(1).strip()] = pm.group(2).strip()
            calls.append({
                "id": f"xml_call_{idx}",
                "name": fn_name,
                "arguments_raw": json.dumps(params, ensure_ascii=False),
                "arguments": params,
            })
            continue
        try:
            parsed = json.loads(block)
            if isinstance(parsed, dict) and parsed.get("name"):
                args = parsed.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                calls.append({
                    "id": f"xml_call_{idx}",
                    "name": str(parsed["name"]),
                    "arguments_raw": json.dumps(args, ensure_ascii=False),
                    "arguments": args if isinstance(args, dict) else {},
                })
        except json.JSONDecodeError:
            continue

    cleaned = pattern.sub("", text).strip()
    return calls, cleaned


def build_agent_system_addition(allow_web_search: bool) -> str:
    web_note = (
        "- `web_search`: usa SOLO quando servono notizie o documentazione esterna aggiornata.\n"
        if allow_web_search
        else "- La ricerca web automatica è disattivata su richiesta utente, concentrati sugli strumenti locali del PC.\n"
    )
    return (
        "\n\n[MODALITA AGENTE PC ATTIVA]\n"
        f"Hai accesso reale e diretto al PC Windows dell'utente (workspace predefinito: `{DEFAULT_CWD}`).\n"
        "Regole operative obbligatorie:\n"
        "1. Per QUALSIASI domanda su file, codice, cartelle, processi, GPU, sicurezza della rete, porte aperte, firewall o stato del sistema, CHIAMA prima gli strumenti appropriati (`network_security_audit`, `run_command`, `list_dir`, `read_file`, `grep_search`, `write_file`, `edit_file`) invece di indovinare o dire che non hai accesso.\n"
        f"{web_note}"
        "2. Non inventare mai output di file, porte, IP o comandi che non hai letto direttamente dal risultato di uno strumento in questa sessione.\n"
        "3. Se modifichi file o codice, verifica il risultato prima di rispondere.\n"
        "4. Rispondi in modo chiaro e concreto basandoti sui dati reali osservati dagli strumenti."
    )


async def stream_agent_chat(
    server_url: str,
    model_id: str,
    messages: List[Dict[str, Any]],
    temperature: float,
    max_tokens: int,
    reasoning_effort: Optional[str],
    allow_web_search: bool = True,
    max_steps: int = MAX_AGENT_STEPS,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Esegue un loop multi-step OpenAI `tools` in streaming contro llama-server.
    Produce eventi SSE:
      - {"type": "reasoning", "text": "..."}
      - {"type": "tool_call", "id": ..., "name": ..., "arguments": {...}, "step": int}
      - {"type": "tool_result", "id": ..., "name": ..., "result": "...", "duration_ms": int, "ok": bool}
      - {"type": "content", "text": "..."}
      - {"type": "agent_done", "full_text": "...", "full_reasoning": "...", "tool_events": [...]}
    """
    working_messages: List[Dict[str, Any]] = [dict(m) for m in messages]
    active_tools = AGENT_TOOLS if allow_web_search else [
        t for t in AGENT_TOOLS if t["function"]["name"] != "web_search"
    ]

    accumulated_final_text = ""
    accumulated_reasoning = ""
    tool_trace: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=180.0) as client:
        for step in range(1, max_steps + 1):
            payload: Dict[str, Any] = {
                "model": model_id,
                "messages": working_messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
                "tools": active_tools,
                "tool_choice": "auto",
            }
            if reasoning_effort and "gpt-oss" in model_id.lower():
                payload["reasoning_effort"] = reasoning_effort

            step_text = ""
            step_reasoning = ""
            tool_chunks: Dict[int, Dict[str, str]] = {}
            suppressed_xml_buffer = ""
            inside_xml_tool = False

            async with client.stream(
                "POST",
                f"{server_url}/v1/chat/completions",
                json=payload,
            ) as resp:
                if resp.status_code != 200:
                    err_body = await resp.aread()
                    err_msg = err_body.decode(errors="ignore")
                    yield {"type": "content", "text": f"\n[Errore Agent LLM ({resp.status_code})]: {err_msg}"}
                    accumulated_final_text += f"\n[Errore Agent LLM ({resp.status_code})]: {err_msg}"
                    break

                async for line in resp.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data_str = line[6:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk_json = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue

                    choices = chunk_json.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}

                    if delta.get("reasoning_content"):
                        r_chunk = delta["reasoning_content"]
                        step_reasoning += r_chunk
                        accumulated_reasoning += r_chunk
                        yield {"type": "reasoning", "text": r_chunk}

                    if delta.get("tool_calls"):
                        for tc in delta["tool_calls"]:
                            idx = int(tc.get("index", 0))
                            entry = tool_chunks.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                entry["id"] = tc["id"]
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                entry["name"] += fn["name"]
                            if fn.get("arguments"):
                                entry["arguments"] += fn["arguments"]

                    if delta.get("content"):
                        c_chunk = delta["content"]
                        step_text += c_chunk

                        # Hide raw <tool_call>...</tool_call> XML tags from live UI stream if model emits fallback XML
                        combined = suppressed_xml_buffer + c_chunk
                        if inside_xml_tool:
                            suppressed_xml_buffer = combined
                            if "</tool_call>" in suppressed_xml_buffer:
                                after = suppressed_xml_buffer.split("</tool_call>", 1)[1]
                                suppressed_xml_buffer = ""
                                inside_xml_tool = False
                                if after:
                                    accumulated_final_text += after
                                    yield {"type": "content", "text": after}
                            continue

                        if "<tool_call" in combined:
                            before, rest = combined.split("<tool_call", 1)
                            if before:
                                accumulated_final_text += before
                                yield {"type": "content", "text": before}
                            suppressed_xml_buffer = "<tool_call" + rest
                            inside_xml_tool = True
                            continue

                        # Hold potential partial prefix '<tool_cal...' briefly
                        if combined.endswith("<") or any(combined.endswith("<tool_call"[:k]) for k in range(1, 10)):
                            suppressed_xml_buffer = combined
                            continue

                        suppressed_xml_buffer = ""
                        accumulated_final_text += combined
                        yield {"type": "content", "text": combined}

            if suppressed_xml_buffer and not inside_xml_tool:
                accumulated_final_text += suppressed_xml_buffer
                yield {"type": "content", "text": suppressed_xml_buffer}

            # Resolve structured tool calls first, else XML fallback
            parsed_calls: List[Dict[str, Any]] = []
            if tool_chunks:
                for idx in sorted(tool_chunks.keys()):
                    raw = tool_chunks[idx]
                    fn_name = raw["name"].strip()
                    raw_args = raw["arguments"].strip() or "{}"
                    try:
                        args_obj = json.loads(raw_args)
                    except json.JSONDecodeError:
                        args_obj = {}
                    parsed_calls.append({
                        "id": raw["id"] or f"call_{step}_{idx}",
                        "name": fn_name,
                        "arguments_raw": raw_args,
                        "arguments": args_obj if isinstance(args_obj, dict) else {},
                    })
            elif "<tool_call>" in step_text:
                xml_calls, cleaned_text = _parse_xml_tool_calls(step_text)
                if xml_calls:
                    parsed_calls = xml_calls
                    step_text = cleaned_text

            if not parsed_calls:
                break

            # Append assistant tool-call turn to conversation history for next ReAct iteration
            assistant_turn: Dict[str, Any] = {
                "role": "assistant",
                "content": step_text if step_text.strip() else None,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments_raw"]},
                    }
                    for tc in parsed_calls
                ],
            }
            working_messages.append(assistant_turn)

            # Execute each requested tool and stream live status + results
            for tc in parsed_calls:
                yield {
                    "type": "tool_call",
                    "id": tc["id"],
                    "name": tc["name"],
                    "arguments": tc["arguments"],
                    "step": step,
                }
                t0 = time.perf_counter()
                result_text = await execute_tool(tc["name"], tc["arguments"])
                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                ok = not result_text.startswith("ERROR:")

                tool_trace.append({
                    "id": tc["id"],
                    "step": step,
                    "name": tc["name"],
                    "arguments": tc["arguments"],
                    "result_preview": _truncate(result_text, 1200),
                    "duration_ms": elapsed_ms,
                    "ok": ok,
                })
                yield {
                    "type": "tool_result",
                    "id": tc["id"],
                    "name": tc["name"],
                    "result": _truncate(result_text, 1200),
                    "duration_ms": elapsed_ms,
                    "ok": ok,
                }
                working_messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_text,
                })

            if step == max_steps:
                limit_note = "\n\n[Limite massimo di iterazioni agente raggiunto; riepilogo basato sui dati raccolti.]"
                accumulated_final_text += limit_note
                yield {"type": "content", "text": limit_note}

    yield {
        "type": "agent_done",
        "full_text": accumulated_final_text.strip(),
        "full_reasoning": accumulated_reasoning.strip(),
        "tool_events": tool_trace,
    }
