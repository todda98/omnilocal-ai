# Supervise Worker Session (Universal: Antigravity / Codex / Claude Code / Gemini / OpenRouter)

A local worker session (e.g. **Qwen4 35B A3B** via Strata `:18500`, `pi`, or OmniLocal `/loop`) is running operational work. Supervise it selectively: let the local model handle edits, commands, and tests, inspect progress, and intervene only on blockers or final verification.

**Task and completion criteria (optional):** [INSERT HERE OR LEAVE BLANK]

## Shared Workspace Paths (Windows / PowerShell)
- **Coordination state:** `agent-loop/runtime/<loop_id>/LOOP_STATE.md`
- **Shared help inbox:** `agent-loop/inbox/` (or `agent-loop/runtime/<loop_id>/PI_HELP/`)

## 1. Connect and Observe
- Inspect `LOOP_STATE.md` and recent terminal/SSE output. Do not duplicate the worker run.
- Watch for atomic `H1.md`, `H2.md`... files (ignore `*.tmp`).

## 2. Supervise Selectively
- Format every correction concisely: **observed problem -> next action -> verification**.
- Let productive tool sequences finish without interrupting.

## 3. Atomic Help Protocol (Windows PowerShell)
Worker writes atomically before waiting:
```powershell
@'
HELP H1
Current step:
Specific question:
Tried / relevant evidence:
Blocked: yes or no
'@ | Set-Content -Encoding UTF8 'C:\Users\Matteo\Documents\Unsloth Studio\Projects\Revers Engineer app\omnilocal.ai\agent-loop\inbox\H1.tmp'
Move-Item -Force '...\H1.tmp' '...\H1.md'
```
Supervisor (Antigravity, Codex CLI, Claude Code, or automated OpenRouter API) writes the reply atomically into `R1.md`:
```powershell
@'
REPLY H1
observed problem -> next action -> verification
'@ | Set-Content -Encoding UTF8 '...\inbox\R1.tmp'
Move-Item -Force '...\inbox\R1.tmp' '...\inbox\R1.md'
```

## 4. Bound Loops & Escalation
- Track compact state only (`LOOP_STATE.md`).
- After **two ineffective corrections on the same blocker**, stop repeating: change approach, narrow scope, or solve the smallest hard piece directly.

## 5. Finish on Evidence
- Worker completion claims trigger direct verification (lint, build, tests, runtime checks), never blind acceptance.
