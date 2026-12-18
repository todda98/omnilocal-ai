/**
 * Riduttore puro dello stato SSE lato frontend (OL-18).
 * Separa gestione eventi/accumulo/telemetria da React e dalle chiamate di rete in useChat.
 */
import type { AgentMeta, CompactionInfo, Message, MessageTelemetry, PlanStepItem, SavedMemoryPill, ToolEvent } from '../types.ts';
import type { ChatSseEvent } from './sse.ts';

export interface ActiveStreamState {
  finalContent: string;
  finalReasoning: string;
  finalTools: ToolEvent[];
  finalPlanSteps: PlanStepItem[];
  savedMemories: SavedMemoryPill[];
  compactionInfo: CompactionInfo | null;
  streamAgentMeta: AgentMeta | null;
  pendingApprovals: Array<{ call_id: string; tool: string; arguments: Record<string, unknown> }>;
  progressText: string;
  ttsSentenceBuf: string;
  gotDone: boolean;
  chunkUnits: number;
  toolStreamChars: number;
  streamStartMs: number;
  donePayload: Extract<ChatSseEvent, { type: 'done' }> | null;
}

export function createInitialStreamState(streamStartMs: number): ActiveStreamState {
  return {
    finalContent: '',
    finalReasoning: '',
    finalTools: [],
    finalPlanSteps: [],
    savedMemories: [],
    compactionInfo: null,
    streamAgentMeta: null,
    pendingApprovals: [],
    progressText: '',
    ttsSentenceBuf: '',
    gotDone: false,
    chunkUnits: 0,
    toolStreamChars: 0,
    streamStartMs,
    donePayload: null,
  };
}

export interface ReduceSseStepResult {
  state: ActiveStreamState;
  ttsSentences: string[];
  clearStats: boolean;
  statsChanged: boolean;
  toolsUpdated: boolean;
  planUpdated: boolean;
  reasoningUpdated: boolean;
  contentUpdated: boolean;
  approvalsUpdated: boolean;
  agentUpdated: boolean;
  progressUpdated: boolean;
  wavBase64: string | null;
}

export function reduceChatSseEvent(
  prev: ActiveStreamState,
  data: ChatSseEvent,
  options: { allowReasoning: boolean; collectTtsSentences?: boolean },
): ReduceSseStepResult {
  const next: ActiveStreamState = { ...prev };
  const ttsSentences: string[] = [];
  let clearStats = false;
  let statsChanged = false;
  let toolsUpdated = false;
  let planUpdated = false;
  let reasoningUpdated = false;
  let contentUpdated = false;
  let approvalsUpdated = false;
  let agentUpdated = false;
  let progressUpdated = false;
  let wavBase64: string | null = null;

  if (data.type === 'status') {
    next.progressText = data.message || '';
    progressUpdated = true;
  } else if (data.type === 'agent_handoff' && data.agent_meta) {
    next.streamAgentMeta = data.agent_meta;
    agentUpdated = true;
  } else if (data.type === 'memory_saved' && Array.isArray(data.items) && data.items.length > 0) {
    next.savedMemories = [...prev.savedMemories, ...data.items];
  } else if (data.type === 'context_compacted' && data.info) {
    next.compactionInfo = data.info;
  } else if (data.type === 'plan_steps' && Array.isArray(data.steps)) {
    next.finalPlanSteps = data.steps;
    planUpdated = true;
  } else if (data.type === 'tool_progress') {
    if (data.message) {
      next.progressText = data.message;
      progressUpdated = true;
    } else {
      const deltaChars = Math.max(0, Number(data.delta_chars || 0));
      next.toolStreamChars = prev.toolStreamChars + deltaChars;
      next.chunkUnits = prev.chunkUnits + Math.max(1, Math.round(deltaChars / 4));
      const kb = (Math.max(Number(data.total_chars || 0), 0) / 1024).toFixed(1);
      const fnName = data.name || 'tool';
      next.progressText = `Generazione ${fnName} (${kb} KB)...`;
      progressUpdated = true;
    }
    statsChanged = true;
  } else if (data.type === 'tool_call') {
    next.progressText = `Esecuzione tool PC: ${data.name}...`;
    progressUpdated = true;
    next.finalTools = [
      ...prev.finalTools,
      {
        id: data.id,
        step: data.step,
        name: data.name,
        arguments: data.arguments || {},
        status: 'running',
      },
    ];
    toolsUpdated = true;
    statsChanged = true;
  } else if (data.type === 'tool_approval_required') {
    const callId = data.call_id || data.id || '';
    if (!prev.pendingApprovals.some(a => a.call_id === callId)) {
      next.pendingApprovals = [
        ...prev.pendingApprovals,
        {
          call_id: callId,
          tool: data.tool,
          arguments: data.arguments || {},
        },
      ];
      approvalsUpdated = true;
    }
  } else if (data.type === 'tool_result') {
    const idx = prev.finalTools.findIndex(t => t.id === data.id);
    const updated: ToolEvent = {
      ...(idx >= 0 ? prev.finalTools[idx] : { id: data.id, name: data.name || '' }),
      result_preview: data.result,
      duration_ms: data.duration_ms,
      ok: data.ok,
      status: data.ok ? 'done' : 'error',
      ...(data.mcp_app ? { mcp_app: data.mcp_app } : {}),
    };
    const nextTools = [...prev.finalTools];
    if (idx >= 0) nextTools[idx] = updated;
    else nextTools.push(updated);
    next.finalTools = nextTools;
    toolsUpdated = true;
    statsChanged = true;
  } else if (data.type === 'reasoning') {
    if (options.allowReasoning) {
      next.finalReasoning = prev.finalReasoning + data.delta;
      next.chunkUnits = prev.chunkUnits + 1;
      reasoningUpdated = true;
      statsChanged = true;
    }
  } else if (data.type === 'content') {
    next.progressText = '';
    next.finalContent = prev.finalContent + data.delta;
    next.chunkUnits = prev.chunkUnits + 1;
    progressUpdated = true;
    contentUpdated = true;
    statsChanged = true;

    if (options.collectTtsSentences) {
      next.ttsSentenceBuf = prev.ttsSentenceBuf + data.delta;
      while (true) {
        const match = next.ttsSentenceBuf.match(/^([\s\S]{18,}?(?:[.!?]+(?:\s+|$)|\n+))/);
        if (!match) break;
        const sentenceChunk = match[1];
        next.ttsSentenceBuf = next.ttsSentenceBuf.slice(sentenceChunk.length);
        ttsSentences.push(sentenceChunk);
      }
    }
  } else if (data.type === 'tts' && data.wav_b64) {
    wavBase64 = data.wav_b64;
  } else if (data.type === 'error') {
    next.progressText = '';
    next.pendingApprovals = [];
    next.finalContent = prev.finalContent + (prev.finalContent ? '\n\n' : '') + `⚠️ ${data.error || 'Errore durante la generazione.'}`;
    progressUpdated = true;
    approvalsUpdated = true;
    contentUpdated = true;
  } else if (data.type === 'done') {
    next.gotDone = true;
    next.donePayload = data;
    next.pendingApprovals = [];
    next.progressText = '';
    clearStats = true;
  }

  return {
    state: next,
    ttsSentences,
    clearStats,
    statsChanged,
    toolsUpdated,
    planUpdated,
    reasoningUpdated,
    contentUpdated,
    approvalsUpdated,
    agentUpdated,
    progressUpdated,
    wavBase64,
  };
}

export function buildFinalizedAssistantMessage(
  state: ActiveStreamState,
  options: {
    msgId: string;
    conversationId: string;
    effectiveModel: string;
    allowReasoning: boolean;
    nowMs: number;
    createdAt?: string;
  },
): { message: Message; ttsTail: string | null } {
  const { msgId, conversationId, effectiveModel, allowReasoning, nowMs } = options;
  const created_at = options.createdAt || new Date().toISOString();
  const elapsedFallback = Number(Math.max(0.1, (nowMs - state.streamStartMs) / 1000).toFixed(2));
  const estTokensFallback = Math.max(
    state.chunkUnits,
    Math.round((state.finalContent.length + state.finalReasoning.length + state.toolStreamChars) / 3.8),
  );

  if (state.gotDone && state.donePayload) {
    const data = state.donePayload;
    const telemetry: MessageTelemetry = data.telemetry || {
      duration_s: elapsedFallback,
      completion_tokens: estTokensFallback,
      tokens_per_sec: Number((estTokensFallback / Math.max(0.1, elapsedFallback)).toFixed(1)),
    };
    const resolvedAgentMeta = data.agent_meta || state.streamAgentMeta || null;
    const message: Message = {
      id: msgId,
      conversation_id: conversationId,
      role: 'assistant',
      content: data.content || state.finalContent,
      reasoning_content: allowReasoning ? data.reasoning || state.finalReasoning : undefined,
      tool_events: data.tool_events && data.tool_events.length > 0 ? data.tool_events : state.finalTools,
      plan_steps: data.plan_steps && data.plan_steps.length > 0 ? data.plan_steps : state.finalPlanSteps,
      telemetry,
      agent_meta: resolvedAgentMeta,
      saved_memories: (data.saved_memories && data.saved_memories.length > 0) ? data.saved_memories : (state.savedMemories.length > 0 ? state.savedMemories : undefined),
      compaction_info: data.compaction_info ?? state.compactionInfo ?? null,
      model: data.model || effectiveModel,
      created_at,
    };
    const trimmedTail = state.ttsSentenceBuf.trim();
    const ttsTail = trimmedTail || (!state.finalContent.trim() && data.content ? data.content : null);
    return { message, ttsTail };
  }

  return {
    message: {
      id: msgId,
      conversation_id: conversationId,
      role: 'assistant',
      content:
        state.finalContent.trim() ||
        '⚠️ Lo stream si è chiuso in modo imprevisto prima del completamento. Riprova o controlla i log del backend.',
      reasoning_content: allowReasoning ? state.finalReasoning || undefined : undefined,
      tool_events: state.finalTools,
      plan_steps: state.finalPlanSteps,
      telemetry: {
        duration_s: elapsedFallback,
        completion_tokens: Math.max(state.chunkUnits, Math.round(state.finalContent.length / 3.8)),
        tokens_per_sec: Number((Math.max(state.chunkUnits, 1) / Math.max(0.1, elapsedFallback)).toFixed(1)),
      },
      model: effectiveModel,
      created_at,
    },
    ttsTail: null,
  };
}
