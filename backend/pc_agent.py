import os
import re
import json
import time
import shutil
import asyncio
import fnmatch
import platform
import subprocess
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

import httpx

import search as web_search_mod

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_CWD = PROJECT_ROOT

HOST_OS = platform.system()  # "Windows", "Linux", "Darwin"
IS_WINDOWS = HOST_OS == "Windows"

MAX_AGENT_STEPS = 10
MAX_OUTPUT_CHARS = 14000
DEFAULT_CMD_TIMEOUT = 30
MAX_CMD_TIMEOUT = 120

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
    r"\bshutdown\s+(-h|-r|now)\b",
    r"\brestart-computer\b",
    r"\bstop-computer\b",
    r"\brm\s+-rf\s+/(\s|$|\*)",
    r"\bmkfs(\.[a-z0-9]+)?\b",
    r"\bdd\s+if=.*of=/dev/(sd|nvme|vd|disk)",
    r"\b(rd|rmdir)\s+/s\s+/q\s+[a-z]:\\",
    r"\bdel\s+/[fqsa\s]*[a-z]:\\",
    r"\bremove-item\b.*-recurse.*[a-z]:\\(windows|program files|users)?\b['\"]?\s*$",
    r"\bcipher\s+/w:",
]


def get_host_shell_info() -> Dict[str, str]:
    if IS_WINDOWS:
        pwsh = shutil.which("pwsh")
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        return {
            "os": HOST_OS,
            "release": platform.release(),
            "arch": platform.machine(),
            "shell": "PowerShell" if (pwsh or ps) else "cmd",
            "shell_bin": pwsh or ps or "cmd.exe",
        }
    shell_bin = shutil.which("bash") or os.environ.get("SHELL") or "/bin/sh"
    return {
        "os": HOST_OS,
        "release": platform.release(),
        "arch": platform.machine(),
        "shell": Path(shell_bin).name,
        "shell_bin": shell_bin,
    }


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit - 250]
    return f"{head}\n... [TRUNCATED: {len(text) - len(head)} chars omitted]"


def _resolve_path(raw_path: str, base_dir: Path = DEFAULT_CWD) -> Path:
    cleaned = os.path.expanduser((raw_path or ".").strip().strip('"').strip("'"))
    p = Path(cleaned)
    if not p.is_absolute():
        p = base_dir / p
    return p.resolve()


def _is_protected_system_path(path: Path, access_level: str = "standard") -> bool:
    if access_level == "full":
        return False
    norm = str(path).lower().replace("\\", "/")
    if IS_WINDOWS:
        return norm.startswith("c:/windows/") or norm == "c:/windows"
    protected_prefixes = ("/system/", "/bin/", "/sbin/", "/usr/bin/", "/usr/sbin/", "/boot/", "/dev/")
    return norm in ("/", "/system", "/bin", "/sbin", "/boot") or any(norm.startswith(p) for p in protected_prefixes)


def _is_dangerous_command(cmd: str, access_level: str = "standard") -> Optional[str]:
    if access_level == "full":
        return None
    lower = cmd.lower()
    for pat in DANGEROUS_CMD_PATTERNS:
        if re.search(pat, lower):
            return f"Blocked dangerous command matching `{pat}` in standard mode (enable Full Access in Settings to override)"
    return None


def _run_shell_sync(command: str, cwd: Path, timeout_sec: int) -> Dict[str, Any]:
    timeout = max(1, min(int(timeout_sec or DEFAULT_CMD_TIMEOUT), MAX_CMD_TIMEOUT))
    work_dir = str(cwd if cwd.exists() else DEFAULT_CWD)
    shell_info = get_host_shell_info()
    shell_bin = shell_info["shell_bin"]

    if IS_WINDOWS and "powershell" in shell_bin.lower() or shell_bin.lower().endswith("pwsh.exe"):
        wrapped = (
            "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
            "$OutputEncoding = [System.Text.Encoding]::UTF8; "
            f"{command}"
        )
        cmd_argv = [shell_bin, "-NoProfile", "-NonInteractive", "-Command", wrapped]
    elif IS_WINDOWS:
        cmd_argv = ["cmd.exe", "/c", command]
    else:
        flag = "-lc" if shell_bin.endswith("bash") else "-c"
        cmd_argv = [shell_bin, flag, command]

    proc = subprocess.run(
        cmd_argv,
        cwd=work_dir,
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


def _tool_write_file(path: str, content: str, access_level: str = "standard") -> str:
    target = _resolve_path(path)
    if _is_protected_system_path(target, access_level):
        return f"ERROR: Refusing write to protected OS path `{target}` in standard mode."
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        existed = target.exists()
        with open(target, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        action = "Overwrote" if existed else "Created"
        return f"{action} {target} ({len(content)} chars, {content.count(chr(10)) + 1} lines)."
    except Exception as exc:
        return f"ERROR writing {target}: {exc}"


def _tool_edit_file(path: str, target_text: str, replacement: str, access_level: str = "standard") -> str:
    target = _resolve_path(path)
    if _is_protected_system_path(target, access_level):
        return f"ERROR: Refusing edit on protected OS path `{target}` in standard mode."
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


def _tool_delete_path(path: str, access_level: str = "standard") -> str:
    target = _resolve_path(path)
    if _is_protected_system_path(target, access_level):
        return f"ERROR: Refusing delete on protected OS path `{target}` in standard mode."
    if not target.exists():
        return f"ERROR: Path not found: {target}"
    try:
        if target.is_file() or target.is_symlink():
            target.unlink()
            return f"Deleted file: {target}"
        if target.is_dir():
            if access_level == "full":
                shutil.rmtree(target)
                return f"Recursively deleted directory: {target}"
            target.rmdir()
            return f"Deleted empty directory: {target} (non-empty dirs require Full Access or explicit shell)"
    except Exception as exc:
        return f"ERROR deleting {target}: {exc}"
    return f"ERROR: Unsupported path type: {target}"


def _tool_run_command(
    command: str,
    cwd: str = "",
    timeout_sec: int = DEFAULT_CMD_TIMEOUT,
    access_level: str = "standard",
) -> str:
    if not (command or "").strip():
        return "ERROR: Empty command."
    danger = _is_dangerous_command(command, access_level)
    if danger:
        return f"ERROR: {danger}"
    work_dir = _resolve_path(cwd) if cwd else DEFAULT_CWD
    try:
        res = _run_shell_sync(command, work_dir, timeout_sec)
        parts = [f"OS: {HOST_OS}", f"CWD: {work_dir}", f"Exit Code: {res['exit_code']}"]
        if res["stdout"]:
            parts.append(f"STDOUT:\n{res['stdout']}")
        if res["stderr"]:
            parts.append(f"STDERR:\n{res['stderr']}")
        return "\n".join(parts)
    except subprocess.TimeoutExpired:
        return f"ERROR: Command timed out after {timeout_sec}s."
    except Exception as exc:
        return f"ERROR executing command: {exc}"


def _tool_get_system_info(access_level: str = "standard") -> str:
    """Restituisce stato hardware, OS, volumi/dischi, strumenti CLI e dispositivi mobili ADB collegati."""
    shell_info = get_host_shell_info()
    lines = [
        "=== HOST SYSTEM INFO ===",
        f"OS: {platform.platform()} ({shell_info['os']} {shell_info['arch']})",
        f"Shell: {shell_info['shell']} ({shell_info['shell_bin']})",
        f"Hostname: {platform.node()}",
        f"Home Dir: {Path.home()}",
        f"Project Workspace: {DEFAULT_CWD}",
        f"Agent Permission Tier: {access_level.upper()}",
        f"CPU Cores (logical): {os.cpu_count()}",
    ]

    # Disk volumes across Windows / macOS / Linux
    disks: List[str] = []
    if IS_WINDOWS:
        import string
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if drive.exists():
                try:
                    u = shutil.disk_usage(drive)
                    disks.append(f"{letter}:\\ ({u.free // (1024**3)} GB free / {u.total // (1024**3)} GB total)")
                except OSError:
                    disks.append(f"{letter}:\\")
    else:
        for mount in ("/", str(Path.home()), "/Volumes"):
            mp = Path(mount)
            if mp.exists():
                try:
                    u = shutil.disk_usage(mp)
                    disks.append(f"{mount} ({u.free // (1024**3)} GB free / {u.total // (1024**3)} GB total)")
                except OSError:
                    pass
    if disks:
        lines.append("Storage / Drives: " + " | ".join(disks))

    # Available dev / ops CLIs & connected Android devices via ADB
    cli_names = ["git", "python", "python3", "node", "npm", "docker", "adb", "tailscale", "nvidia-smi"]
    found_clis = [c for c in cli_names if shutil.which(c)]
    lines.append("Detected CLIs: " + (", ".join(found_clis) if found_clis else "none"))

    if shutil.which("adb"):
        try:
            adb = subprocess.run(["adb", "devices", "-l"], capture_output=True, text=True, timeout=4)
            adb_out = (adb.stdout or "").strip()
            if adb_out:
                lines.append(f"=== CONNECTED ANDROID / ADB DEVICES ===\n{adb_out}")
        except Exception:
            pass

    return _truncate("\n".join(lines))


def _find_tailscale_bin() -> Optional[str]:
    candidates = [
        shutil.which("tailscale"),
        r"C:\Program Files\Tailscale\tailscale.exe",
        "/Applications/Tailscale.app/Contents/MacOS/Tailscale",
        "/usr/bin/tailscale",
        "/usr/local/bin/tailscale",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


def _tool_network_security_audit(access_level: str = "standard") -> str:
    """Audit di sicurezza multipiattaforma (Windows, Linux, macOS): porte TCP, firewall, Tailscale e configurazione OmniLocal."""
    findings: List[str] = []
    report_sections: List[str] = []

    try:
        if IS_WINDOWS:
            script = r"""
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
        elif HOST_OS == "Darwin":
            script = r"""
echo "=== LISTENING PORTS ==="
lsof -iTCP -sTCP:LISTEN -n -P 2>/dev/null || netstat -anv -p tcp | grep LISTEN
echo "=== INTERFACES ==="
ifconfig | grep "inet " | grep -v "127.0.0.1"
echo "=== FIREWALL PROFILES ==="
/usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate 2>/dev/null || echo "macOS Firewall status unavailable without sudo"
"""
        else:
            script = r"""
echo "=== LISTENING PORTS ==="
ss -tulpen 2>/dev/null || netstat -tuln 2>/dev/null || echo "No ss/netstat found"
echo "=== INTERFACES ==="
ip -4 -brief addr 2>/dev/null || ifconfig 2>/dev/null | grep "inet "
echo "=== FIREWALL PROFILES ==="
(ufw status 2>/dev/null || firewall-cmd --state 2>/dev/null || echo "ufw/firewalld non attivi o privilegi root richiesti")
"""
        shell_res = _run_shell_sync(script, DEFAULT_CWD, 15)
        raw_out = shell_res.get("stdout", "")
        report_sections.append(raw_out)

        exposed_ports = [
            line.strip()
            for line in raw_out.splitlines()
            if ("0.0.0.0:" in line or ":::" in line or "*:" in line)
        ]
        if exposed_ports:
            findings.append(
                f"WARN: {len(exposed_ports)} servizi in ascolto su tutte le interfacce (0.0.0.0 / *): "
                + ", ".join(p.split()[0] for p in exposed_ports[:10])
            )
        if (
            "NON ATTIVO" in raw_out
            or "State                                 OFF" in raw_out
            or "Status: inactive" in raw_out
            or "disabled" in raw_out.lower()
        ):
            findings.append("CRITICAL: Firewall di sistema disattivato o inattivo!")
        else:
            findings.append("OK: Firewall host rilevato attivo (o gestito a livello OS).")
    except Exception as exc:
        report_sections.append(f"ERROR inspecting OS sockets/firewall on {HOST_OS}: {exc}")

    # Cross-platform Tailscale status & Serve/Funnel exposure
    ts_lines: List[str] = ["=== TAILSCALE ==="]
    ts_bin = _find_tailscale_bin()
    if ts_bin:
        try:
            ts_ip = subprocess.run([ts_bin, "ip", "-4"], capture_output=True, text=True, timeout=5)
            ts_lines.append(f"Tailscale IPv4: {(ts_ip.stdout or ts_ip.stderr).strip()}")
            ts_serve = subprocess.run([ts_bin, "serve", "status"], capture_output=True, text=True, timeout=5)
            serve_out = (ts_serve.stdout or ts_serve.stderr or "").strip()
            ts_lines.append(f"Tailscale Serve:\n{serve_out}")
            ts_funnel = subprocess.run([ts_bin, "funnel", "status"], capture_output=True, text=True, timeout=5)
            funnel_out = (ts_funnel.stdout or ts_funnel.stderr or "").strip()
            ts_lines.append(f"Tailscale Funnel:\n{funnel_out}")
            if "Funnel on" in funnel_out or ("https://" in funnel_out and "No serve config" not in funnel_out):
                findings.append("CRITICAL: Tailscale Funnel attivo! Controllare servizi esposti su internet pubblico.")
            else:
                findings.append("OK: Tailscale Funnel pubblico disattivo (rete privata VPN).")
        except Exception as exc:
            ts_lines.append(f"Tailscale check error: {exc}")
    else:
        ts_lines.append("Tailscale CLI non rilevato su questo host.")
    report_sections.append("\n".join(ts_lines))

    api_token = os.environ.get("OMNILOCAL_API_TOKEN", "").strip()
    role = os.environ.get("OMNILOCAL_ROLE", "coordinator").strip().lower()
    omni_lines = [
        "=== OMNILOCAL POSTURE ===",
        f"Host OS: {HOST_OS} ({platform.machine()})",
        f"Role: {role}",
        f"Agent Permission Tier: {access_level}",
        f"OMNILOCAL_API_TOKEN: {'SET (len=' + str(len(api_token)) + ')' if api_token else 'NOT SET (API access open on LAN/Tailscale without bearer token)'}",
        f"PC Agent Mode: {'DISABLED on worker role' if role == 'worker' else 'ENABLED on local host'}",
    ]
    if not api_token:
        findings.append("WARN: OMNILOCAL_API_TOKEN non impostato: chiunque raggiunga la porta 8000 su LAN/VPN puo chiamare le API.")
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
            "name": "get_system_info",
            "description": "Inspect the host machine's OS, shell, hardware CPU/drives, available developer CLIs, and connected Android ADB devices.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List files and subdirectories in any folder on the host computer (supports absolute paths, ~, and relative workspace paths).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Directory path (default '.').",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a line range from any text or code file on the host computer.",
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
            "description": "Create or overwrite a file on the host computer with exact content.",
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
            "name": "delete_path",
            "description": "Delete a file or directory on the host computer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Target file or directory path to delete."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Execute a shell command (PowerShell on Windows, bash/sh on Linux/macOS) to inspect processes, apps, USB/ADB phones, git, tests, packages, or system configuration.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to execute."},
                    "cwd": {"type": "string", "description": "Optional working directory."},
                    "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 30, max 120)."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "network_security_audit",
            "description": "Cross-platform security audit: listening TCP ports, exposed interfaces, OS firewall status, Tailscale Serve/Funnel exposure, and OmniLocal auth posture.",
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
    {
        "type": "function",
        "function": {
            "name": "delegate_subagent",
            "description": "Spawn a specialized sub-agent with its own clean context and full PC/network tools (up to 4 autonomous steps) to investigate or execute a distinct sub-task and return a verified summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "role": {
                        "type": "string",
                        "description": "Specialist role title, e.g. 'Security Auditor', 'Code Researcher', 'SysAdmin', 'Verifier'.",
                    },
                    "task": {
                        "type": "string",
                        "description": "Clear, concrete task assignment and what the sub-agent should return.",
                    },
                },
                "required": ["role", "task"],
            },
        },
    },
]


SLASH_COMMANDS: List[Dict[str, Any]] = [
    {
        "command": "plan",
        "title": "Planner & Architetto",
        "badge": "Pianifica",
        "description": "Ispeziona file e architettura, poi produce un piano operativo passo-passo prima di modificare.",
        "placeholder": "obiettivo o feature da progettare...",
        "default_prompt": "Analizza la struttura del progetto corrente e prepara un piano operativo dettagliato passo-passo.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /plan - ARCHITETTO & PLANNER]\n"
            "Obiettivo: esplora prima i file e il contesto reale (`list_dir`, `grep_search`, `read_file`), individua vincoli e impatti, "
            "e restituisci un piano chiaro a step numerati prima di proporre o applicare modifiche."
        ),
    },
    {
        "command": "audit",
        "title": "Security & Network Auditor",
        "badge": "Sicurezza",
        "description": "Controlla porte TCP aperte, firewall OS, esposizione Tailscale e token API di sicurezza.",
        "placeholder": "ambito da verificare (opzionale)...",
        "default_prompt": "Esegui un audit completo della sicurezza della rete e dell'host segnalando eventuali criticita.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /audit - SECURITY & NETWORK AUDITOR]\n"
            "Obiettivo: chiama subito `network_security_audit` e `get_system_info`, verifica porte in ascolto (0.0.0.0 vs 127.0.0.1), "
            "firewall, Tailscale Funnel/Serve e configurazione API, poi classifica criticita e rimedi pratici."
        ),
    },
    {
        "command": "coder",
        "title": "Full-Stack Code Agent",
        "badge": "Codice",
        "description": "Esplora file, implementa modifiche pulite con edit_file/write_file ed esegue test e build.",
        "placeholder": "modifica o feature da implementare...",
        "default_prompt": "Analizza il codebase corrente e verifica lo stato dei componenti principali.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /coder - SENIOR FULL-STACK ENGINEER]\n"
            "Obiettivo: cerca prima con `grep_search`/`read_file` le righe esatte, scrivi codice pulito e verifica sempre compilazione o test con `run_command`."
        ),
    },
    {
        "command": "team",
        "title": "Multi-Agent Swarm",
        "badge": "Sub-Agenti",
        "description": "Coordina sotto-agenti specializzati (Analyst, Coder, Verifier) tramite delegate_subagent.",
        "placeholder": "task complesso da dividere tra piu agenti...",
        "default_prompt": "Analizza lo stato completo di sistema, codice e sicurezza di OmniLocal usando sotto-agenti specializzati e produci un report unificato.",
        "enable_web": True,
        "system_directive": (
            "[AGENTE ATTIVO: /team - COORDINATORE MULTI-AGENTE]\n"
            "Obiettivo: scomponi il task in 2 o 3 ruoli specializzati distinti e invoca obbligatoriamente `delegate_subagent(role=..., task=...)` "
            "per ciascuno prima di sintetizzare il risultato finale."
        ),
    },
    {
        "command": "sys",
        "title": "SysAdmin & Hardware",
        "badge": "Sistema",
        "description": "Diagnostica OS, dischi, CPU/GPU, processi attivi e dispositivi Android collegati via ADB.",
        "placeholder": "controllo hardware/processi (opzionale)...",
        "default_prompt": "Mostra lo stato completo del sistema: OS, shell, dischi, GPU/processi principali e dispositivi ADB collegati.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /sys - SYSADMIN & HARDWARE DIAGNOSTICIAN]\n"
            "Obiettivo: esegui subito `get_system_info` e (se utile) comandi di diagnostica live con `run_command` per riportare metriche reali."
        ),
    },
    {
        "command": "fix",
        "title": "Bug Hunter & Auto-Fix",
        "badge": "Debug",
        "description": "Analizza log o stacktrace, trova la root cause nel codice, applica la patch e verifica.",
        "placeholder": "errore o comportamento da risolvere...",
        "default_prompt": "Controlla i log recenti del server e cerca eventuali errori o warning nei file di progetto.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /fix - BUG HUNTER & AUTO-FIXER]\n"
            "Obiettivo: individua la causa radice leggendo file e log reali con gli strumenti, applica la correzione minima con `edit_file` e verificala."
        ),
    },
    {
        "command": "research",
        "title": "Deep Web Researcher",
        "badge": "Web Search",
        "description": "Esegue ricerche web mirate con web_search e sintetizza fonti aggiornate con URL reali.",
        "placeholder": "argomento o documentazione da cercare...",
        "default_prompt": "Dimmi quale argomento o documentazione aggiornata vuoi approfondire online.",
        "enable_web": True,
        "system_directive": (
            "[AGENTE ATTIVO: /research - DEEP WEB RESEARCHER]\n"
            "Obiettivo: usa `web_search` con query mirate per raccogliere dati aggiornati e cita sempre gli URL trovati."
        ),
    },
    {
        "command": "terminal",
        "title": "Direct Shell Executor",
        "badge": "Shell",
        "description": "Esegue comandi reali su PowerShell / Bash dell'host e interpreta l'output.",
        "placeholder": "comando o operazione da eseguire...",
        "default_prompt": "Verifica la directory corrente e i processi principali attivi.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /terminal - DIRECT SHELL EXECUTOR]\n"
            "Obiettivo: traduci la richiesta in comandi precisi tramite `run_command` sulla shell nativa dell'host e riporta fedelmente exit code e output."
        ),
    },
]


def get_slash_commands() -> List[Dict[str, Any]]:
    return [
        {
            "command": c["command"],
            "title": c["title"],
            "badge": c["badge"],
            "description": c["description"],
            "placeholder": c["placeholder"],
        }
        for c in SLASH_COMMANDS
    ]


def resolve_slash_command(raw_message: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Se il messaggio inizia con /comando, restituisce i metadati dell'agente e il prompt espanso."""
    text = (raw_message or "").strip()
    if not text.startswith("/"):
        return None, raw_message
    match = re.match(r"^/([a-zA-Z0-9_-]+)(?:\s+(.*))?$", text, re.DOTALL)
    if not match:
        return None, raw_message
    cmd_name = match.group(1).lower()
    remainder = (match.group(2) or "").strip()
    for meta in SLASH_COMMANDS:
        if meta["command"] == cmd_name:
            effective = remainder if remainder else meta["default_prompt"]
            return meta, effective
    return None, raw_message


async def execute_tool(name: str, args: Dict[str, Any], access_level: str = "standard") -> str:
    """Esegue in modo asincrono uno degli strumenti PC Agent e restituisce il risultato testuale."""
    if name == "get_system_info":
        return await asyncio.to_thread(_tool_get_system_info, access_level)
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
            access_level,
        )
    if name == "edit_file":
        return await asyncio.to_thread(
            _tool_edit_file,
            str(args.get("path", "")),
            str(args.get("target", "")),
            str(args.get("replacement", "")),
            access_level,
        )
    if name == "delete_path":
        return await asyncio.to_thread(
            _tool_delete_path,
            str(args.get("path", "")),
            access_level,
        )
    if name == "run_command":
        return await asyncio.to_thread(
            _tool_run_command,
            str(args.get("command", "")),
            str(args.get("cwd", "")),
            args.get("timeout_sec", DEFAULT_CMD_TIMEOUT),
            access_level,
        )
    if name == "network_security_audit":
        return await asyncio.to_thread(_tool_network_security_audit, access_level)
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


def build_agent_system_addition(allow_web_search: bool, access_level: str = "standard") -> str:
    shell_info = get_host_shell_info()
    perm_desc = (
        "ACCESSO TOTALE COMPLETO (nessun blocco su cartelle/comandi di sistema, opera con massima attenzione)"
        if access_level == "full"
        else "Accesso completo a file utente, progetti, rete e shell (protetti solo file core/formattazione OS)"
    )
    web_note = (
        "- `web_search`: usa SOLO quando servono notizie o documentazione esterna aggiornata.\n"
        if allow_web_search
        else "- La ricerca web automatica è disattivata su richiesta utente, concentrati sugli strumenti locali del sistema.\n"
    )
    return (
        "\n\n[MODALITA AGENTE SISTEMA ATTIVA]\n"
        f"Host corrente: {shell_info['os']} {shell_info['release']} ({shell_info['arch']}) | Shell: {shell_info['shell']} | Home: `{Path.home()}` | Workspace: `{DEFAULT_CWD}`\n"
        f"Livello permessi: {perm_desc}\n"
        "Regole operative obbligatorie:\n"
        "1. Per QUALSIASI domanda su file, cartelle, sistema operativo, hardware, processi, app, dispositivi Android/ADB, sicurezza rete, porte aperte o firewall, CHIAMA prima gli strumenti appropriati (`get_system_info`, `network_security_audit`, `run_command`, `list_dir`, `read_file`, `grep_search`, `write_file`, `edit_file`, `delete_path`) invece di indovinare o dire che non hai accesso.\n"
        f"{web_note}"
        "2. Non inventare mai output di file, porte, IP o comandi che non hai osservato direttamente dal risultato di uno strumento in questa sessione.\n"
        "3. Se modifichi file o configurazioni, verifica sempre l'esito prima di rispondere.\n"
        "4. Rispondi in modo chiaro, concreto e fedele ai dati reali osservati."
    )


async def run_subagent(
    role: str,
    task: str,
    server_url: str,
    model_id: str,
    temperature: float,
    allow_web_search: bool,
    access_level: str,
) -> str:
    """Esegue un sub-agente isolato fino a 4 step operativi senza ricorsione infinita."""
    sys_msg = (
        f"Sei un sub-agente specializzato con ruolo '{role}'. "
        f"Esegui con precisione il task assegnato usando gli strumenti locali e restituisci un riepilogo tecnico conciso basato solo sui dati osservati."
        + build_agent_system_addition(allow_web_search=allow_web_search, access_level=access_level)
    )
    sub_messages = [
        {"role": "system", "content": sys_msg},
        {"role": "user", "content": task},
    ]
    sub_text = ""
    sub_tools: List[str] = []
    async for ev in stream_agent_chat(
        server_url=server_url,
        model_id=model_id,
        messages=sub_messages,
        temperature=max(0.2, min(temperature, 0.7)),
        max_tokens=1536,
        reasoning_effort=None,
        allow_web_search=allow_web_search,
        access_level=access_level,
        max_steps=4,
        allow_subagents=False,
    ):
        if ev.get("type") == "tool_call":
            sub_tools.append(str(ev.get("name")))
        elif ev.get("type") == "agent_done":
            sub_text = ev.get("full_text") or ""
    used = ", ".join(sub_tools) if sub_tools else "nessuno"
    return _truncate(f"[Sub-Agent '{role}' | tool usati: {used}]\n{sub_text or '(nessun output)'}", MAX_OUTPUT_CHARS // 2)


async def stream_agent_chat(
    server_url: str,
    model_id: str,
    messages: List[Dict[str, Any]],
    temperature: float,
    max_tokens: int,
    reasoning_effort: Optional[str],
    allow_web_search: bool = True,
    access_level: str = "standard",
    max_steps: int = MAX_AGENT_STEPS,
    allow_subagents: bool = True,
) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Loop multi-step OpenAI `tools` in streaming contro llama-server (multipiattaforma Windows/Linux/macOS).
    """
    working_messages: List[Dict[str, Any]] = [dict(m) for m in messages]
    active_tools = [
        t
        for t in AGENT_TOOLS
        if (allow_web_search or t["function"]["name"] != "web_search")
        and (allow_subagents or t["function"]["name"] != "delegate_subagent")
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

                        if combined.endswith("<") or any(combined.endswith("<tool_call"[:k]) for k in range(1, 10)):
                            suppressed_xml_buffer = combined
                            continue

                        suppressed_xml_buffer = ""
                        accumulated_final_text += combined
                        yield {"type": "content", "text": combined}

            if suppressed_xml_buffer and not inside_xml_tool:
                accumulated_final_text += suppressed_xml_buffer
                yield {"type": "content", "text": suppressed_xml_buffer}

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

            for tc in parsed_calls:
                yield {
                    "type": "tool_call",
                    "id": tc["id"],
                    "name": tc["name"],
                    "arguments": tc["arguments"],
                    "step": step,
                }
                t0 = time.perf_counter()
                if tc["name"] == "delegate_subagent" and allow_subagents:
                    role_arg = str(tc["arguments"].get("role", "Specialist"))
                    task_arg = str(tc["arguments"].get("task", ""))
                    result_text = await run_subagent(
                        role=role_arg,
                        task=task_arg,
                        server_url=server_url,
                        model_id=model_id,
                        temperature=temperature,
                        allow_web_search=allow_web_search,
                        access_level=access_level,
                    )
                else:
                    result_text = await execute_tool(tc["name"], tc["arguments"], access_level=access_level)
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
