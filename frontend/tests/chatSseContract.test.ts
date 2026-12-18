import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildFinalizedAssistantMessage,
  createInitialStreamState,
  reduceChatSseEvent,
} from '../src/lib/chatStreamReducer.ts';
import { consumeSseJsonStream, type ChatSseEvent } from '../src/lib/sse.ts';

function makeSseResponse(chunks: string[]): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(stream, { status: 200, headers: { 'Content-Type': 'text/event-stream' } });
}

test('OL-18: flusso SSE normale gestisce chunk spezzati, reasoning e telemetria done', async () => {
  const resp = makeSseResponse([
    'data: {"type":"status","message":"Connessione..."}\n\ndata: {"type":"reasoning","del',
    'ta":"Reasoning... "}\n\ndata: {"type":"content","delta":"Hello "}\n\ndata: {"type":"content","delta":"Alex!"}\n\n',
    'data: {"type":"done","content":"Hello Alex!","reasoning":"Reasoning...","telemetry":{"duration_s":0.8,"ttft_s":0.12,"completion_tokens":12,"tokens_per_sec":42.5},"model":"qwen4"}\n\ndata: [DONE]\n\n',
  ]);

  let st = createInitialStreamState(1000);
  await consumeSseJsonStream<ChatSseEvent>(resp, ev => {
    st = reduceChatSseEvent(st, ev, { allowReasoning: true }).state;
  });

  assert.equal(st.gotDone, true);
  const { message } = buildFinalizedAssistantMessage(st, {
    msgId: 'm1',
    conversationId: 'c1',
    effectiveModel: 'fallback',
    allowReasoning: true,
    nowMs: 1800,
  });
  assert.equal(message.content, 'Hello Alex!');
  assert.equal(message.reasoning_content, 'Reasoning...');
  assert.equal(message.telemetry?.ttft_s, 0.12);
  assert.equal(message.telemetry?.tokens_per_sec, 42.5);
  assert.equal(message.model, 'qwen4');
});

test('OL-18: contratto approval + tool_progress + tool_result non duplica richieste pendenti', () => {
  let st = createInitialStreamState(100);
  const events: ChatSseEvent[] = [
    { type: 'plan_steps', steps: [{ id: 's1', title: 'Leggi file', status: 'running' }] },
    { type: 'tool_call', id: 'tc1', step: 1, name: 'read_file', arguments: { path: 'README.md' } },
    { type: 'tool_progress', name: 'read_file', delta_chars: 1024, total_chars: 2048 },
    { type: 'tool_approval_required', call_id: 'ap1', tool: 'run_command', arguments: { command: 'ls' } },
    { type: 'tool_approval_required', call_id: 'ap1', tool: 'run_command', arguments: { command: 'ls' } },
    { type: 'tool_result', id: 'tc1', name: 'read_file', result: 'OK', duration_ms: 15, ok: true },
    { type: 'done', content: 'Fatto.' },
  ];

  for (const ev of events) {
    st = reduceChatSseEvent(st, ev, { allowReasoning: true }).state;
  }

  assert.equal(st.finalPlanSteps.length, 1);
  assert.equal(st.finalTools.length, 1);
  assert.equal(st.finalTools[0].status, 'done');
  assert.equal(st.finalTools[0].result_preview, 'OK');
  assert.equal(st.pendingApprovals.length, 0); // ripulita su done
  assert.equal(st.donePayload?.content, 'Fatto.');
});

test('OL-18: reasoning_effort off nasconde delta reasoning e chiusura prematura produce fallback leggibile', () => {
  let st = createInitialStreamState(1000);
  st = reduceChatSseEvent(st, { type: 'reasoning', delta: 'segreto' }, { allowReasoning: false }).state;
  st = reduceChatSseEvent(st, { type: 'error', error: 'Upstream 502' }, { allowReasoning: false }).state;

  const { message } = buildFinalizedAssistantMessage(st, {
    msgId: 'm2',
    conversationId: 'c1',
    effectiveModel: 'qwen4',
    allowReasoning: false,
    nowMs: 2500,
  });

  assert.equal(st.gotDone, false);
  assert.equal(message.reasoning_content, undefined);
  assert.match(message.content, /Upstream 502/);
});
