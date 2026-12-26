"""
OmniLocal AI - Catalogo strumenti e slash commands del PC Agent (estratto da pc_agent.py).
Contiene solo dati (schema function-calling AGENT_TOOLS, SLASH_COMMANDS) e i due
helper di risoluzione senza dipendenze dal runtime dell'agente.
"""
import re
from typing import Any, Dict, List, Optional, Tuple


AGENT_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_skill",
            "description": "Load the full instructions of an available Skill (SKILL.md) on demand when the user's request matches one of the skills listed in the prompt.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Exact skill name from the Skills index (e.g. 'daily-briefing', 'code-review-checklist').",
                    }
                },
                "required": ["name"],
            },
        },
    },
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
                    "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 60, max 150)."},
                    "background": {"type": "boolean", "description": "Set true for long-running servers, watchers, or builds to run asynchronously in background and inspect via manage_task."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "manage_task",
            "description": "Inspect or stop asynchronous background tasks started with run_command(background=true).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["list", "status", "kill"], "description": "Action to perform."},
                    "task_id": {"type": "string", "description": "Task identifier (e.g. 'bg_1'), required for status/kill."},
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_steps",
            "description": "Publish and update a live progress checklist shown to the user in OmniLocal chat. Use it for ANY task requiring 2+ concrete actions: call it before starting, resend the full steps array at each status change, and finish with all steps done or failed before the final answer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "status": {"type": "string", "enum": ["pending", "in_progress", "done", "failed"]},
                            },
                            "required": ["title", "status"],
                        },
                    }
                },
                "required": ["steps"],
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
            "description": "Search public internet websites via DuckDuckGo for real-time news, crypto/stock prices, current events, or documentation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Concise web search query (always include current year e.g. 2026 for recent news/prices)."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "Fetch live text or JSON from an HTTP/HTTPS URL (news article, docs page, or public API like CoinGecko).",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full http:// or https:// URL to fetch."}
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "browser_inspect",
            "description": "Render any webpage URL (http/https) or local workspace HTML file in a real headless Chromium browser to capture a PNG screenshot (shown directly in OmniLocal chat), read rendered text, and detect real JavaScript console errors or uncaught exceptions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {"type": "string", "description": "http(s) URL or local workspace HTML path (e.g. 'scratch/sistema_solare/index.html')."},
                    "width": {"type": "integer", "description": "Viewport width in px (default 1280)."},
                    "height": {"type": "integer", "description": "Viewport height in px (default 760)."},
                    "wait_ms": {"type": "integer", "description": "Wait duration after navigation in ms (default 1200)."},
                    "save_screenshot": {"type": "boolean", "description": "Save a PNG screenshot under scratch/_previews/ (default true)."},
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ocr_image",
            "description": "Extract readable text from an image/screenshot file (PNG/JPG/WebP) using zero-VRAM system OCR.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the image file (e.g. 'scratch/_uploads/...png')."}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "vision_describe",
            "description": "Visually inspect and describe any photo, landscape, chart, diagram, object, or UI image using the local Qwen3-VL-2B Vision Sidecar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to the image file (e.g. 'scratch/_uploads/...jpg')."},
                    "question": {"type": "string", "description": "Optional specific visual question about the image."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "computer_control",
            "description": "Autonomous real computer-use on this Windows PC: captures its OWN live screenshots (never ask the user for screenshots), sees them with the active vision-capable model, and performs real mouse/keyboard actions in a observe-decide-act-verify loop. Use for GUI tasks: open and draw in MS Paint, click/type in apps, browse a visible UI, etc. Supports generic reference material (image, PDF, DOCX/PPTX/XLSX, text/code/CSV/JSON, audio transcription, URL, data URL or inline text) via 'references', so it can draw from a painting photo, follow a document, replicate a UI, etc. Requires explicit user approval at start; the user can stop anytime with Ctrl+Alt+Q or by creating scratch/computer_agent/STOP.",
            "parameters": {
                "type": "object",
                "properties": {
                    "goal": {
                        "type": "string",
                        "description": "Concrete visual goal in natural language, e.g. 'Apri Paint, massimizza e disegna un ritratto astratto stile Picasso con piu colori; salva il risultato'.",
                    },
                    "references": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional generic reference material for the task. Each entry can be: a local file path (absolute/relative, or a filename from scratch/_uploads) such as an image, PDF, DOCX/PPTX/XLSX, TXT/MD/CSV/JSON/code, audio (transcribed with Whisper if ready); an http(s) URL; a data URL; or plain inline text. Examples: ['scratch/_uploads/mondrian.jpg'] or ['C:\\\\docs\\\\brief.pdf', 'usa colori caldi']. Max 8 items, max 3 images.",
                    },
                    "max_steps": {
                        "type": "integer",
                        "description": "Max observe-decide-act steps (default 30, max 80).",
                    },
                    "max_seconds": {
                        "type": "integer",
                        "description": "Time budget in seconds (default 240, max 600).",
                    },
                },
                "required": ["goal"],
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
    {
        "type": "function",
        "function": {
            "name": "ask_agent",
            "description": "Consult another custom agent (by name or id) and receive its answer. The exchange is recorded in the inter-agent history visible to the user. Use it when another agent's expertise or memory is needed for the current task.",
            "parameters": {
                "type": "object",
                "properties": {
                    "agent": {
                        "type": "string",
                        "description": "Target agent name or id (as listed in the system prompt).",
                    },
                    "message": {
                        "type": "string",
                        "description": "Question or request to send to the other agent (what you need from it).",
                    },
                },
                "required": ["agent", "message"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_memory",
            "description": "Persist a durable fact, user preference, project architecture note, or decision into global long-term memory so it is remembered across ALL future chats and projects.",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Concise self-contained fact to remember permanently."},
                    "category": {"type": "string", "enum": ["identity", "preference", "project", "fact", "rule"], "description": "Memory category."},
                    "scope": {"type": "string", "enum": ["global", "project"], "description": "'global' shares across all chats and projects; 'project' tags a project."},
                    "importance": {"type": "integer", "description": "1 (low) to 5 (critical permanent identity/rule)."},
                    "keywords": {"type": "string", "description": "Optional search keywords."},
                },
                "required": ["content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_memory",
            "description": "Search persistent long-term memory and recent session summaries across ALL past chats and projects.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Topic, keyword, project name, or concept to recall."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forget_memory",
            "description": "Delete memories matching a keyword or phrase when the user asks to forget or update old info.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Keyword or phrase to remove from long-term memory."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "email_list_messages",
            "description": "List or search recent emails from configured local IMAP accounts (returns UID, subject, sender, date, unread flag).",
            "parameters": {
                "type": "object",
                "properties": {
                    "folder": {"type": "string", "description": "IMAP folder name (default 'INBOX')."},
                    "query": {"type": "string", "description": "Optional text filter across subject, sender, or body."},
                    "unread_only": {"type": "boolean", "description": "If true, list only unread messages."},
                    "limit": {"type": "integer", "description": "Max messages to return (default 15, max 40)."},
                    "account_id": {"type": "string", "description": "Optional specific email account ID."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "email_read_message",
            "description": "Read the full decoded text body and attachments list of an email by its UID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "uid": {"type": "string", "description": "IMAP UID returned by email_list_messages."},
                    "folder": {"type": "string", "description": "IMAP folder (default 'INBOX')."},
                    "account_id": {"type": "string", "description": "Optional specific email account ID."},
                },
                "required": ["uid"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "email_send_message",
            "description": "Send an email via configured local SMTP account (always requires explicit user approval before sending).",
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Recipient email address."},
                    "subject": {"type": "string", "description": "Email subject."},
                    "body": {"type": "string", "description": "Plain text email body."},
                    "cc": {"type": "string", "description": "Optional CC recipient."},
                    "account_id": {"type": "string", "description": "Optional specific sender account ID."},
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "health_get_summary",
            "description": "Get aggregated Samsung Health / Android Health Connect biometrics summary (steps, sleep duration, heart rate, weight, workouts, SpO2) for the past N days.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Number of days to aggregate (default 30, max 365)."}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "health_query_metrics",
            "description": "Query detailed timestamped health/fitness records (steps, sleep, heart_rate, weight, workout, spo2, blood_pressure) from local storage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "metric_type": {
                        "type": "string",
                        "description": "Optional metric filter: steps, sleep, heart_rate, weight, workout, spo2, blood_pressure, calories.",
                    },
                    "days": {"type": "integer", "description": "Lookback window in days (default 14)."},
                    "limit": {"type": "integer", "description": "Max records to return (default 40)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "health_log_metric",
            "description": "Quickly log a manual health entry from chat or voice (e.g., hydration in ml, weight in kg, body_fat %, blood_pressure '120/78', or symptom/note).",
            "parameters": {
                "type": "object",
                "properties": {
                    "metric_type": {
                        "type": "string",
                        "description": "One of: hydration, weight, body_fat, blood_pressure, symptom, other.",
                    },
                    "value_num": {"type": "number", "description": "Numeric value (e.g. 500 for hydration ml, 77.4 for weight kg)."},
                    "value_text": {"type": "string", "description": "Text value (e.g. '120/78' for blood_pressure or symptom description)."},
                    "unit": {"type": "string", "description": "Optional unit (ml, kg, %, mmHg)."},
                    "notes": {"type": "string", "description": "Optional context note."},
                },
                "required": ["metric_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "worldfin_overview",
            "description": "Read-only overview from the local WorldFin quantitative terminal (health, paper portfolio, watchlists, dashboard summary, momentum state).",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "worldfin_analyze_ticker",
            "description": "Query WorldFin in read-only mode for a stock/ETF/crypto ticker (quote, fairvalue, ratios, solidity, forecast, smc, seasonality, news).",
            "parameters": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string", "description": "Ticker symbol (e.g. AAPL, NVDA, BTC-USD)."},
                    "sections": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional subset of: quote, fairvalue, ratios, solidity, forecast, smc, seasonality, news.",
                    },
                },
                "required": ["symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "google_calendar_list_events",
            "description": "List upcoming events from connected Google Calendar (title, start/end time, location, description).",
            "parameters": {
                "type": "object",
                "properties": {
                    "days_ahead": {"type": "integer", "description": "Number of days ahead to check (default 7, max 180)."},
                    "max_results": {"type": "integer", "description": "Max events to return (default 20)."},
                    "query": {"type": "string", "description": "Optional text search across event title/description."},
                    "account_id": {"type": "string", "description": "Optional specific Google account ID."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "google_calendar_create_event",
            "description": "Create an event in the connected Google Calendar (always requires explicit user approval before writing).",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "Event title."},
                    "start_iso": {"type": "string", "description": "Start ISO timestamp e.g. '2026-12-16T15:00:00+01:00' or all-day 'YYYY-MM-DD'."},
                    "end_iso": {"type": "string", "description": "Optional end ISO timestamp (defaults to +1h)."},
                    "description": {"type": "string", "description": "Optional event notes."},
                    "location": {"type": "string", "description": "Optional location."},
                    "account_id": {"type": "string", "description": "Optional specific Google account ID."},
                },
                "required": ["summary", "start_iso"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pantry_list",
            "description": "List pantry/household stock items with quantities, units, thresholds, expiry and status (ok/low/out/expiring/expired). Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Optional text filter on name, category or location."},
                    "low_only": {"type": "boolean", "description": "If true, only items that are low, out of stock or expired."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pantry_low_stock",
            "description": "Return pantry alerts: low/out-of-stock items and products expiring within a horizon. Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Expiry horizon in days (default 5)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pantry_add",
            "description": "Add stock to a pantry item (merges by name+unit). NEVER modifies quantities without explicit user confirmation: call first without confirmed to get a preview, show it, then call again with confirmed=true only after the user agrees.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Item name, e.g. 'Latte'."},
                    "quantity": {"type": "number", "description": "Quantity to add (default 1)."},
                    "unit": {"type": "string", "description": "Unit, e.g. pz, g, ml, confezioni."},
                    "category": {"type": "string", "description": "Category such as Alimentari, Casa, Igiene, Bevande, Altro."},
                    "min_threshold": {"type": "number", "description": "Optional minimum stock threshold."},
                    "expires_on": {"type": "string", "description": "Optional expiry date YYYY-MM-DD."},
                    "location": {"type": "string", "description": "Optional storage location (dispensa, frigo, freezer)."},
                    "note": {"type": "string", "description": "Optional note."},
                    "confirmed": {"type": "boolean", "description": "Set true ONLY after explicit user confirmation."},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pantry_consume",
            "description": "Consume/remove quantity from a pantry item by item_id or name. NEVER changes stock without explicit user confirmation: first call without confirmed to get a preview, show it, then call again with confirmed=true only after the user agrees.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {"type": "string", "description": "Pantry item id (preferred)."},
                    "name": {"type": "string", "description": "Item name if item_id is unknown."},
                    "quantity": {"type": "number", "description": "Quantity consumed."},
                    "unit": {"type": "string", "description": "Optional unit check/override."},
                    "note": {"type": "string", "description": "Optional reason/note."},
                    "confirmed": {"type": "boolean", "description": "Set true ONLY after explicit user confirmation."},
                },
                "required": ["quantity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pantry_update",
            "description": "Update an item's threshold, expiry, location, category, note or rename it. Requires explicit user confirmation: preview first without confirmed, then call with confirmed=true.",
            "parameters": {
                "type": "object",
                "properties": {
                    "item_id": {"type": "string", "description": "Pantry item id (preferred)."},
                    "name": {"type": "string", "description": "Item name if item_id is unknown."},
                    "replacement_name": {"type": "string", "description": "New name if renaming."},
                    "quantity": {"type": "number", "description": "New quantity (optional)."},
                    "unit": {"type": "string", "description": "New unit (optional)."},
                    "category": {"type": "string", "description": "New category (optional)."},
                    "min_threshold": {"type": "number", "description": "New minimum threshold."},
                    "expires_on": {"type": "string", "description": "Expiry date YYYY-MM-DD."},
                    "location": {"type": "string", "description": "Storage location."},
                    "note": {"type": "string", "description": "Note."},
                    "confirmed": {"type": "boolean", "description": "Set true ONLY after explicit user confirmation."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "program_factory_create",
            "description": "App Factory: crea una nuova app web personale sotto programs/<slug>/ con un template statico sincronizzato con OmniLocal e la registra in Programmi. Usalo quando l'utente chiede di creare un'app o un programma fatto dall'AI. Dopo la creazione scrivi il codice con program_factory_write_files. L'app è subito disponibile su /apps/<slug>/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nome breve dell'app (es. 'Spese casa')."},
                    "description": {"type": "string", "description": "Descrizione di cosa fa l'app."},
                    "slug": {"type": "string", "description": "Identificativo opzionale (a-z, 0-9, trattino)."},
                    "template": {"type": "string", "description": "Template iniziale: 'static' (default)."},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "program_factory_write_files",
            "description": "App Factory: scrive o aggiorna file di testo dentro programs/<slug>/ (es. index.html, styles.css, app.js). Supporta sottocartelle. I file sono serviti subito su /apps/<slug>/; usa window.OmniApp.load()/save() per lo stato persistente condiviso con OmniLocal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {"type": "string", "description": "Slug dell'app creata con program_factory_create."},
                    "files": {
                        "type": "object",
                        "description": "Mappa percorso relativo -> contenuto testuale completo. Es. {\"index.html\": \"<!doctype html>...\", \"app.js\": \"...\"}.",
                        "additionalProperties": {"type": "string"},
                    },
                },
                "required": ["slug", "files"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "program_factory_read_file",
            "description": "App Factory: legge un file di testo di un'app in programs/<slug>/ (es. per controllare o correggere il codice). Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "slug": {"type": "string", "description": "Slug dell'app."},
                    "path": {"type": "string", "description": "Percorso relativo, es. 'app.js'."},
                    "max_chars": {"type": "integer", "description": "Massimo caratteri restituiti (default 20000)."},
                },
                "required": ["slug", "path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "app_list",
            "description": "Elenca tutte le app web interne create in OmniLocal (App Factory) con slug, nome, descrizione e URL (/apps/<slug>/). Read-only.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "app_state_get",
            "description": "Legge lo stato salvato di un'app interna (es. 'expense-tracker' o una app creata con App Factory). Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_id": {"type": "string", "description": "ID app, es. 'expense-tracker' o lo slug di App Factory."},
                    "max_chars": {"type": "integer", "description": "Massimo caratteri JSON restituiti (default 12000)."},
                },
                "required": ["app_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "app_state_set",
            "description": "Salva o aggiorna lo stato JSON condiviso di un'app interna creata con App Factory (/api/apps/<app_id>/state). Usalo per popolare o aggiornare dati nell'app (es. schede allenamento, piani, checklist) così appaiono subito nell'interfaccia dell'app. Con merge=true (default) preserva le altre chiavi già salvate dall'utente (es. massimali o storico).",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_id": {"type": "string", "description": "Slug dell'app interna (es. trovato con app_list)."},
                    "state": {
                        "type": "object",
                        "description": "Oggetto JSON da salvare o unire nello stato dell'app.",
                    },
                    "merge": {
                        "type": "boolean",
                        "description": "Se true (default), unisce le chiavi con lo stato esistente senza cancellare altri dati salvati.",
                    },
                },
                "required": ["app_id", "state"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "expense_tracker_summary",
            "description": "Riepilogo finanziario personale dai dati dell'app interna Spese — Expense Tracker: entrate/spese del periodo, spese per categoria, budget mensili, saldi conti, andamento ultimi 6 mesi, investimenti e movimenti recenti. Usalo per consigli, report e analisi delle finanze dell'utente. Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "period": {"type": "string", "description": "Periodo: 'current' (mese corrente, default), 'YYYY-MM', 'YYYY', 'last-N' (ultimi N mesi, es. last-3), 'all'."},
                    "recent_limit": {"type": "integer", "description": "Quanti movimenti recenti includere (default 20, max 50)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "expense_tracker_search_transactions",
            "description": "Cerca nei movimenti dell'app Spese — Expense Tracker per testo, categoria, conto, date e importo. Utile per verificare spese specifiche, merchant o abbonamenti. Read-only.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Testo da cercare nella descrizione o nota (es. 'Netflix')."},
                    "category": {"type": "string", "description": "Categoria (nome o id, es. 'Alimentari' o 'groceries')."},
                    "account": {"type": "string", "description": "Nome conto (es. Revolut)."},
                    "date_from": {"type": "string", "description": "Data inizio YYYY-MM-DD."},
                    "date_to": {"type": "string", "description": "Data fine YYYY-MM-DD."},
                    "min_amount": {"type": "number", "description": "Importo assoluto minimo."},
                    "max_amount": {"type": "number", "description": "Importo assoluto massimo."},
                    "limit": {"type": "integer", "description": "Numero massimo risultati (default 50, max 200)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "shopping_add",
            "description": "Add an item to the shared shopping list (does not change pantry stock).",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Product to buy."},
                    "quantity": {"type": "number", "description": "Quantity (default 1)."},
                    "unit": {"type": "string", "description": "Unit (default pz)."},
                    "category": {"type": "string", "description": "Category."},
                    "note": {"type": "string", "description": "Optional note."},
                },
                "required": ["name"],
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
            "[AGENTE ATTIVO: /plan - ARCHITETTO & PLANNER AUTONOMO]\n"
            "Operativita stile Antigravity:\n"
            "1. Esplora davvero il progetto e l'host con `list_dir`, `grep_search`, `read_file` e `get_system_info` (o `delegate_subagent` per analisi parallele su backend/frontend).\n"
            "2. Verifica file reali, simboli esatti, dipendenze e possibili rischi.\n"
            "3. Restituisci un piano operativo dettagliato passo-passo con percorsi file e comandi esatti, senza modificare nulla finche l'utente non approva (a meno che non chieda di procedere subito)."
        ),
    },
    {
        "command": "audit",
        "title": "Security & Network Auditor",
        "badge": "Sicurezza",
        "description": "Deep audit reale: eseguibili su porte TCP/UDP, connessioni attive, firewall, SMB/RDP, LAN, Tailscale e test endpoint.",
        "placeholder": "ambito da verificare (opzionale)...",
        "default_prompt": "Esegui un deep security audit completo di rete, processi esposti, firewall e servizi attivi segnalando ogni rischio reale.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /audit - DEEP SECURITY & PENETRATION AUDITOR]\n"
            "Operativita chirurgica da Senior Security Engineer:\n"
            "1. Chiama `network_security_audit` UNA volta (include gia porte TCP/UDP con percorsi eseguibili reali, connessioni attive, firewall, SMB/RDP, vicini LAN ARP, peer Tailscale e probe live su eventuali Funnel).\n"
            "2. Approfondisci in modo mirato in 1-2 step extra SOLO i processi non di sistema su porte esposte 0.0.0.0/::: (es. `Get-CimInstance Win32_Process -Filter \"ProcessId=...\" | Select ProcessId,Name,CommandLine`), senza ripetere `netstat` o comandi gia eseguiti.\n"
            "3. Distingui nettamente 127.0.0.1 (solo locale), 0.0.0.0 (LAN) e Tailscale Funnel (internet pubblico). Nei rimedi indica comandi verificati (es. `tailscale funnel off` per disattivare il Funnel mantenendo la VPN) e scrivi subito il report completo."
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
            "[AGENTE ATTIVO: /coder - SENIOR FULL-STACK ENGINEER AUTONOMO]\n"
            "Operativita stile Antigravity / Claude Code:\n"
            "1. Cerca sempre i simboli con `grep_search` e leggi il contesto reale con `read_file` prima di modificare.\n"
            "2. Applica modifiche pulite e modulari con `edit_file` o `write_file` su qualsiasi progetto del PC.\n"
            "3. Dopo ogni modifica, ESEGUI compilazione, lint, build o test reali tramite `run_command`: se qualcosa fallisce, leggi l'errore, correggi e riesegui finche tutto passa."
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
            "[AGENTE ATTIVO: /team - COORDINATORE MULTI-AGENTE SWARM]\n"
            "Operativita parallela stile Antigravity:\n"
            "1. Scomponi il task in 2 o 3 sotto-ruoli specializzati (es. 'Code Researcher', 'Security Auditor', 'SysAdmin', 'Verifier').\n"
            "2. Invoca `delegate_subagent(role=..., task=...)` in parallelo in un singolo turno dando a ciascun sub-agente obiettivi chiari e completi.\n"
            "3. Se i risultati mostrano dubbi o file da controllare, approfondisci con un altro turno di tool/verifiche prima della sintesi finale."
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
            "[AGENTE ATTIVO: /sys - SYSADMIN & HARDWARE ENGINEER CON PIENO POTERE]\n"
            "1. Chiama `get_system_info` e poi esegui comandi `run_command` mirati per leggere GPU/VRAM (`nvidia-smi`), RAM, processi piu pesanti, servizi, dischi e smartphone Android via `adb`.\n"
            "2. Se l'utente chiede modifiche di sistema o avvio/riavvio servizi, eseguile con `run_command` e verifica lo stato finale."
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
            "[AGENTE ATTIVO: /fix - BUG HUNTER & AUTO-FIXER AUTONOMO]\n"
            "1. Ispeziona subito log, traceback e processi attivi con `run_command`/`read_file` e cerca la causa radice con `grep_search`.\n"
            "2. Applica la patch minima con `edit_file` (o usa `delegate_subagent` se il bug coinvolge piu file).\n"
            "3. Verifica obbligatoriamente il fix con test/compilazione tramite `run_command` prima di chiudere."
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
            "[AGENTE ATTIVO: /research - DEEP WEB & DOCS RESEARCHER]\n"
            "1. Esegui piu query `web_search` mirate (o incrociale con `read_file`/`grep_search` se riguarda librerie nel progetto).\n"
            "2. Estrai i fatti concreti confrontando piu fonti e cita sempre gli URL esatti."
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
            "[AGENTE ATTIVO: /terminal - DIRECT SHELL & OPS EXECUTOR]\n"
            "1. Traduci la richiesta in comandi precisi su `run_command` (PowerShell su Windows, bash/sh su Linux/macOS).\n"
            "2. Se un comando restituisce errore, diagnosticalo ed esegui il comando corretto finche l'operazione non riesce."
        ),
    },
    {
        "command": "loop",
        "title": "Supervised Agent Loop (Cord.md)",
        "badge": "Worker+Sup",
        "description": "Esegue task in locale (Qwen4 Strata) supervisionati da OpenRouter API oppure da Antigravity/Codex via Cord.md Inbox.",
        "placeholder": "[--openrouter | --inbox] obiettivo da completare in autonomia...",
        "default_prompt": "Verifica lo stato di backend e frontend del progetto e segnala eventuali problemi.",
        "enable_web": False,
        "system_directive": (
            "[AGENTE ATTIVO: /loop - SUPERVISED AGENT LOOP (Cord.md)]\n"
            "Esegue worker locale + supervisore selettivo tramite supervisor_loop.py."
        ),
    },
    {
        "command": "salute",
        "title": "Assistente Salute (100% Locale)",
        "badge": "Salute",
        "persona": "salute",
        "description": "Analisi referti medici, esami e salute personale in modalità 100% locale e isolata.",
        "placeholder": "domanda sui tuoi esami o allega un referto...",
        "default_prompt": "Dimmi quale referto o domanda sulla salute vuoi analizzare insieme.",
        "enable_web": False,
        "system_directive": "",
    },
    {
        "command": "coach",
        "title": "Personal Trainer & Fitness",
        "badge": "Coach",
        "persona": "coach",
        "description": "Schede allenamento, progressioni, recupero e obiettivi fisici.",
        "placeholder": "obiettivo, allenamento o stato fisico...",
        "default_prompt": "Dimmi quale obiettivo o allenamento vuoi pianificare oggi.",
        "enable_web": True,
        "system_directive": "",
    },
    {
        "command": "casa",
        "title": "Controllo Casa & Domotica",
        "badge": "Casa",
        "persona": "casa",
        "description": "Gestione dispositivi smart home, luci, clima e routine.",
        "placeholder": "comando o controllo per la casa...",
        "default_prompt": "Dimmi quale stanza o dispositivo vuoi controllare.",
        "enable_web": False,
        "system_directive": "",
    },
    {
        "command": "mail",
        "title": "Segretario Email & Agenda",
        "badge": "Mail",
        "persona": "mail",
        "description": "Email, scadenze e bozze (sempre locale, conferma prima di inviare).",
        "placeholder": "cerca email, riassumi messaggi o prepara bozza...",
        "default_prompt": "Dimmi quali comunicazioni o appuntamenti vuoi organizzare.",
        "enable_web": False,
        "system_directive": "",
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
