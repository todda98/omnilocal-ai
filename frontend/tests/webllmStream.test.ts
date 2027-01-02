import assert from 'node:assert/strict';
import test from 'node:test';
import {
  executeWebLlmStreamWithEngine,
  resolveWebLlmUiAction,
  type WebLlmEngineLike,
} from '../src/lib/webllmStream.ts';

test('OL-11: stop durante il caricamento (init) annulla senza chiamare completions.create e senza fallback ibrido', async () => {
  const ac = new AbortController();
  let createCalled = false;

  const outcome = await executeWebLlmStreamWithEngine(
    {
      messages: [{ role: 'user', content: 'ciao' }],
      signal: ac.signal,
      onProgress: () => {},
      onDelta: () => {},
    },
    async onProgress => {
      onProgress('Caricamento pesi 30%...');
      ac.abort();
      return {
        chat: {
          completions: {
            create: async () => {
              createCalled = true;
              throw new Error('non deve essere chiamato');
            },
          },
        },
      };
    },
  );

  assert.equal(createCalled, false);
  assert.equal(outcome.status, 'aborted');
  if (outcome.status === 'aborted') {
    assert.equal(outcome.stage, 'during_init');
    assert.equal(outcome.partialText, '');
  }

  const ui = resolveWebLlmUiAction({
    outcome,
    isSameConversation: true,
    isHybrid: true,
    serverOnline: true,
  });
  assert.equal(ui.action, 'clear_only');
  assert.equal(ui.shouldFallbackToServer, false);
});

test('OL-11: stop prima del primo token invoca interruptGenerate, nessun falso errore e nessun fallback ibrido', async () => {
  const ac = new AbortController();
  let interrupted = 0;

  const fakeEngine: WebLlmEngineLike = {
    interruptGenerate: () => {
      interrupted += 1;
    },
    chat: {
      completions: {
        create: async () => ({
          async *[Symbol.asyncIterator]() {
            ac.abort();
            yield { choices: [{ delta: { content: 'Non deve arrivare' } }] };
          },
        }),
      },
    },
  };

  const deltas: string[] = [];
  const outcome = await executeWebLlmStreamWithEngine(
    {
      messages: [{ role: 'user', content: 'ciao' }],
      signal: ac.signal,
      onProgress: () => {},
      onDelta: d => deltas.push(d),
    },
    async () => fakeEngine,
  );

  assert.ok(interrupted >= 1);
  assert.deepEqual(deltas, []);
  assert.equal(outcome.status, 'aborted');
  if (outcome.status === 'aborted') {
    assert.equal(outcome.partialText, '');
  }

  const ui = resolveWebLlmUiAction({
    outcome,
    isSameConversation: true,
    isHybrid: true,
    serverOnline: true,
  });
  assert.equal(ui.action, 'clear_only');
  assert.equal(ui.shouldFallbackToServer, false);
});

test('OL-11: stop a meta risposta conserva testo parziale con etichetta Interrotta, nessun fallback e nessun duplicato', async () => {
  const ac = new AbortController();
  let interrupted = 0;

  const fakeEngine: WebLlmEngineLike = {
    interruptGenerate: async () => {
      interrupted += 1;
    },
    chat: {
      completions: {
        create: async () => ({
          async *[Symbol.asyncIterator]() {
            yield { choices: [{ delta: { content: 'Prima parte ' } }] };
            yield { choices: [{ delta: { content: 'seconda parte' } }] };
            ac.abort();
            yield { choices: [{ delta: { content: ' parte scartata' } }] };
          },
        }),
      },
    },
  };

  const deltas: string[] = [];
  const outcome = await executeWebLlmStreamWithEngine(
    {
      messages: [{ role: 'user', content: 'spiega' }],
      signal: ac.signal,
      onProgress: () => {},
      onDelta: d => deltas.push(d),
    },
    async () => fakeEngine,
  );

  assert.ok(interrupted >= 1);
  assert.deepEqual(deltas, ['Prima parte ', 'seconda parte']);
  assert.equal(outcome.status, 'aborted');
  if (outcome.status === 'aborted') {
    assert.equal(outcome.partialText, 'Prima parte seconda parte');
  }

  const ui = resolveWebLlmUiAction({
    outcome,
    isSameConversation: true,
    isHybrid: true,
    serverOnline: true,
  });
  assert.equal(ui.action, 'append_interrupted');
  assert.equal(ui.shouldFallbackToServer, false);
  if (ui.action === 'append_interrupted') {
    assert.equal(ui.content, 'Prima parte seconda parte\n\n*(Interrotta)*');
  }
});

test('OL-11: vero errore WebGPU (non stop) attiva fallback solo in Ibrido con server online; cambio chat scarta sempre', async () => {
  const fakeEngine: WebLlmEngineLike = {
    chat: {
      completions: {
        create: async () => {
          throw new Error('GPU device lost');
        },
      },
    },
  };

  const outcome = await executeWebLlmStreamWithEngine(
    {
      messages: [{ role: 'user', content: 'test' }],
      onProgress: () => {},
      onDelta: () => {},
    },
    async () => fakeEngine,
  );

  assert.equal(outcome.status, 'error');

  // In Ibrido con server online -> fallback consentito
  const hybUi = resolveWebLlmUiAction({
    outcome,
    isSameConversation: true,
    isHybrid: true,
    serverOnline: true,
  });
  assert.equal(hybUi.action, 'fallback_server');
  assert.equal(hybUi.shouldFallbackToServer, true);

  // In Solo dispositivo -> errore esplicito, nessun fallback
  const devUi = resolveWebLlmUiAction({
    outcome,
    isSameConversation: true,
    isHybrid: false,
    serverOnline: true,
  });
  assert.equal(devUi.action, 'append_error');
  assert.equal(devUi.shouldFallbackToServer, false);

  // Cambio chat durante la generazione -> scarta sempre, nessun messaggio iniettato nella nuova chat
  const switchedUi = resolveWebLlmUiAction({
    outcome: { status: 'aborted', partialText: 'testo vecchio', stage: 'streaming' },
    isSameConversation: false,
    isHybrid: true,
    serverOnline: true,
  });
  assert.equal(switchedUi.action, 'discard_stale_chat');
  assert.equal(switchedUi.shouldFallbackToServer, false);
});

test('WebGPU device-lost / OOM invokes onDeviceLost recovery hook and returns user-friendly error', async () => {
  let resetCalls = 0;
  const outcome = await executeWebLlmStreamWithEngine(
    {
      messages: [{ role: 'user', content: 'hello' }],
      onProgress: () => {},
      onDelta: () => {},
      onDeviceLost: () => {
        resetCalls += 1;
      },
    },
    async () => {
      throw new Error('GPUDevice was lost (out of memory)');
    },
  );
  assert.equal(resetCalls, 1);
  assert.equal(outcome.status, 'error');
  if (outcome.status === 'error') {
    assert.ok(outcome.message.toLowerCase().includes('webgpu'));
  }
});
