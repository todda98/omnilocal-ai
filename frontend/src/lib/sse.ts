import type { AgentMeta, CompactionInfo, McpAppMeta, MessageTelemetry, PlanStepItem, SavedMemoryPill } from '../types';

export type ChatSseEvent =
  | { type: 'status'; message?: string }
  | { type: 'agent_handoff'; agent_meta?: AgentMeta }
  | { type: 'memory_saved'; items?: SavedMemoryPill[]; agent_label?: string }
  | { type: 'context_compacted'; info?: CompactionInfo }
  | { type: 'tool_progress'; name?: string; delta_chars?: number; total_chars?: number; message?: string }
  | { type: 'plan_steps'; steps?: PlanStepItem[] }
  | { type: 'tool_call'; id: string; step?: number; name: string; arguments?: Record<string, any> }
  | { type: 'tool_approval_required'; call_id: string; id?: string; step?: number; tool: string; arguments?: Record<string, any> }
  | { type: 'tool_result'; id: string; name?: string; result?: string; duration_ms?: number; ok?: boolean; mcp_app?: McpAppMeta }
  | { type: 'reasoning'; delta: string }
  | { type: 'content'; delta: string }
  | { type: 'user_injected'; notes?: string[] }
  | { type: 'tts'; wav_b64: string; text?: string }
  | { type: 'error'; error?: string }
  | {
      type: 'done';
      content?: string;
      reasoning?: string;
      tool_events?: any[];
      plan_steps?: PlanStepItem[];
      telemetry?: MessageTelemetry;
      model?: string;
      agent_meta?: AgentMeta;
      saved_memories?: SavedMemoryPill[];
      compaction_info?: CompactionInfo | null;
    };

/**
 * Legge uno stream Server-Sent Events (SSE) JSON da una Response fetch e invoca
 * `onEvent` per ogni pacchetto `data: {...}` valido, gestendo buffer spezzati su più chunk.
 */
export async function consumeSseJsonStream<T = ChatSseEvent>(
  response: Response,
  onEvent: (event: T) => void,
): Promise<void> {
  if (!response.body) {
    throw new Error('Stream SSE non disponibile nella risposta HTTP.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const processLine = (rawLine: string) => {
    if (!rawLine.startsWith('data: ')) return;
    const jsonStr = rawLine.slice(6).trim();
    if (!jsonStr || jsonStr === '[DONE]') return;
    try {
      const parsed = JSON.parse(jsonStr) as T;
      onEvent(parsed);
    } catch (err) {
      console.error('Errore parsing chunk SSE:', err);
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const line of lines) {
      processLine(line);
    }
  }

  buffer += decoder.decode();
  if (buffer.trim()) {
    for (const tailLine of buffer.split('\n')) {
      processLine(tailLine);
    }
  }
}
