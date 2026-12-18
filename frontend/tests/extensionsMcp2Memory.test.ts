import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  buildFinalizedAssistantMessage,
  createInitialStreamState,
  reduceChatSseEvent,
} from '../src/lib/chatStreamReducer.ts';
import { searchSettingsSections } from '../src/lib/settingsRegistry.ts';

describe('SSE Reducer — Memory v2 pills, Compaction & MCP Apps', () => {
  it('propagates memory_saved, context_compacted and tool_result.mcp_app into finalized message', () => {
    let state = createInitialStreamState(1000);

    state = reduceChatSseEvent(
      state,
      {
        type: 'memory_saved',
        items: [{ id: 'm-1', content: 'Preferisco allenarmi al mattino', domain: 'fitness', scope: 'global' }],
      },
      { allowReasoning: false },
    ).state;

    state = reduceChatSseEvent(
      state,
      {
        type: 'context_compacted',
        info: { compacted_messages: 16, kept_recent: 10, before_tokens: 24000, after_tokens: 7200 },
      },
      { allowReasoning: false },
    ).state;

    state = reduceChatSseEvent(
      state,
      { type: 'tool_call', id: 'tc-1', step: 1, name: 'mcp__demo__open_board', arguments: { board: 'main' } },
      { allowReasoning: false },
    ).state;

    state = reduceChatSseEvent(
      state,
      {
        type: 'tool_result',
        id: 'tc-1',
        name: 'mcp__demo__open_board',
        result: 'Board ready',
        duration_ms: 42,
        ok: true,
        mcp_app: {
          server_id: 'srv-1',
          server_name: 'Demo MCP',
          tool_name: 'open_board',
          title: 'Task Board',
          resource_uri: 'ui://demo/board.html',
        },
      },
      { allowReasoning: false },
    ).state;

    state = reduceChatSseEvent(
      state,
      { type: 'done', content: 'Fatto!', model: 'local-test' },
      { allowReasoning: false },
    ).state;

    const { message } = buildFinalizedAssistantMessage(state, {
      msgId: 'msg-1',
      conversationId: 'conv-1',
      effectiveModel: 'local-test',
      allowReasoning: false,
      nowMs: 2500,
    });

    assert.equal(message.saved_memories?.length, 1);
    assert.equal(message.saved_memories?.[0].domain, 'fitness');
    assert.equal(message.compaction_info?.compacted_messages, 16);
    assert.equal(message.tool_events?.[0].mcp_app?.resource_uri, 'ui://demo/board.html');
  });

  it('finds Plugin & Skills section via settings search', () => {
    const matches = searchSettingsSections('skill.md');
    assert.ok(matches.some(m => m.id === 'sec-extensions'));
  });
});
