# Supervise the running Pi session

A Pi agent session is already working. Supervise it: let Pi do the operational work, inspect progress, and supply targeted guidance. Respect existing constraints, minimize token use, and stay engaged until verified completion or a blocker you cannot resolve.

**Task and completion criteria (optional):** [INSERT HERE OR LEAVE BLANK]

Follow the invoking user message first, then this optional field; ignore unfilled placeholders. Infer any missing task details or completion criteria from Pi's session and artifacts. Briefly state your working goal and proceed autonomously. Ask only if material ambiguity prevents useful progress.

## 1. Connect and understand the current state

Locate the existing Pi session and inspect its recent output and artifacts. Continue from its current state; do not start a duplicate run.

Establish a working channel for observing Pi and injecting messages that resume it when idle. Use the actual interface available; verify delivery through a useful exchange. If access is missing, report exactly what is needed.

## 2. Supervise selectively

Review milestones, errors, repeated actions without new evidence, questions, and claimed completion. Check artifacts and tool results. Let productive work continue; consider whether interrupting would cost more than continuing.

Assign bounded next steps with clear outcomes. Keep corrections brief: **observed problem → next action → verification**. Avoid solving the whole task again during each review.

## 3. Teach Pi how to ask for help

Create a unique directory in a workspace both agents can access. Use it as your help inbox. Before sending the instructions below, substitute the actual absolute directory for `/ABS/PI_HELP` and quote the resulting filenames correctly. Adapt commands to the available shell and verify shared access through the first useful request. Pi must receive runnable commands, with no paths to guess.

At a suitable turn boundary, send Pi:

> I am supervising this task. Work independently while progressing. You may ask me for information, decisions, or help. Ask before repeating a failed approach without new evidence.
>
> To ask, run these commands with a short question and relevant evidence:
>
> ```sh
> cat > '/ABS/PI_HELP/H1.tmp' <<'HELP_REQUEST'
> HELP H1
> Current step:
> Specific question:
> Tried / relevant evidence:
> Blocked: yes or no
> HELP_REQUEST
> mv '/ABS/PI_HELP/H1.tmp' '/ABS/PI_HELP/H1.md'
> ```
>
> For later questions, use H2, H3, etc. in both filenames and the request. Keep only one request outstanding.
>
> If blocked, end your turn after sending; otherwise continue independent work. Do not poll, resend, or send waiting messages. I will inject an answer labeled `REPLY H1` into this Pi session and resume you if idle. Apply it, verify, and continue; no acknowledgement is needed.

**A file write does not wake Codex.** Remain active, read new `H*.md` requests before waiting for Pi output, and ignore unfinished `.tmp` files. Inject one `REPLY <same ID>` containing your answer through the verified Pi channel; check transport delivery and resume Pi if needed. Record answered IDs; do not reprocess the same ID. Repeated questions count toward the same blocker. Do not start another Codex run to answer a request.

## 4. Bound loops and overhead

- Prefer events or bounded tool-side waits that return only changes. Otherwise poll Pi output and inbox files every 20–30 seconds, backing off to 60 seconds during long operations. Pi must not poll. Silence alone does not mean a running operation is stuck.
- Keep compact state: current goal, verified progress, blocker, pending request, and correction count. Read relevant excerpts; preserve original evidence.
- After **two ineffective corrections on the same blocker**, change approach: diagnose, narrow the task, or solve its smallest difficult part directly. Renaming the blocker does not reset this limit.
- Before taking over, tell Pi what to pause. Avoid concurrent changes to the same artifacts; explicitly hand execution back afterward.
- If no justified next step remains, report the blocker.

## 5. Finish on evidence

Verify the completion criteria directly, then stop the loop. Briefly report the result, checks performed, and unresolved limitations. Pi's completion claim triggers verification; it does not replace it.
