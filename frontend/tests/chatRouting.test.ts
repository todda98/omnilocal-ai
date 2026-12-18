import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildLocalUserPrompt,
  decideChatRoute,
  executeChatRoutePlan,
  HYBRID_LOCAL_CHAR_LIMIT,
  type ChatRouteInput,
  type RoutedExecutionDeps,
} from '../src/lib/chatRouting.ts';

function makeBaseInput(overrides: Partial<ChatRouteInput> = {}): ChatRouteInput {
  return {
    preference: 'hybrid',
    text: 'Ciao',
    attachments: [],
    webSearch: false,
    agentMode: false,
    pcControl: false,
    webgpuSupported: true,
    deviceVisionSupported: false,
    serverOnline: true,
    engineOnline: true,
    deviceName: 'Pixel 9',
    serverName: 'RTX 4090',
    ...overrides,
  };
}

function makeMockDeps() {
  const calls: string[] = [];
  const deps: RoutedExecutionDeps = {
    createConversation: async () => {
      calls.push('POST:/api/conversations');
      return 'conv-server-1';
    },
    fetchWebContext: async q => {
      calls.push(`GET:/api/search?q=${q}`);
      return 'RISULTATO_WEB';
    },
    runLocalLlm: async (prompt, webCtx) => {
      calls.push(`LOCAL_WEBLLM:len=${prompt.length}:web=${webCtx ? 'yes' : 'no'}`);
      return 'risposta locale';
    },
    openServerStream: async (cid, text) => {
      calls.push(`POST:/api/conversations/${cid}/chat:len=${text.length}`);
    },
  };
  return { calls, deps };
}

test('OL-10: Ibrido 179 vs 180 caratteri instrada rispettivamente Telefono (0 chiamate rete) e PC', async () => {
  assert.equal(HYBRID_LOCAL_CHAR_LIMIT, 180);

  // 179 caratteri -> Telefono locale, ZERO chiamate di rete (neppure /api/conversations).
  const m179 = makeMockDeps();
  const r179 = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'a'.repeat(179) }),
    activeConvId: null,
    deps: m179.deps,
  });
  assert.equal(r179.status, 'executed_device');
  assert.equal(r179.decision.code, 'hybrid_device_short_text');
  assert.equal(r179.decision.networkScope, 'none');
  assert.deepEqual(m179.calls, ['LOCAL_WEBLLM:len=179:web=no']);

  // 180 caratteri -> PC Server.
  const m180 = makeMockDeps();
  const r180 = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'a'.repeat(180) }),
    activeConvId: null,
    deps: m180.deps,
  });
  assert.equal(r180.status, 'executed_server');
  assert.equal(r180.decision.code, 'hybrid_server_long_text');
  assert.equal(r180.decision.networkScope, 'lan_server');
  assert.deepEqual(m180.calls, ['POST:/api/conversations', 'POST:/api/conversations/conv-server-1/chat:len=180']);
});

test('OL-10: Foto con testo breve non va mai a WebLLM testuale (Ibrido -> PC; Solo dispositivo -> conferma o blocco)', async () => {
  const photo = [{ kind: 'image' as const, name: 'scontrino.jpg' }];

  // Ibrido con foto e testo di 10 caratteri -> DEVE andare al server, mai a WebLLM.
  const mHyb = makeMockDeps();
  const rHyb = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'Leggi foto', attachments: photo }),
    activeConvId: 'conv-1',
    deps: mHyb.deps,
  });
  assert.equal(rHyb.status, 'executed_server');
  assert.equal(rHyb.decision.code, 'hybrid_server_vision');
  assert.deepEqual(mHyb.calls, ['POST:/api/conversations/conv-1/chat:len=10']);

  // Solo dispositivo con foto + server online -> chiede conferma, ZERO chiamate finche' non confermato.
  const mDevAsk = makeMockDeps();
  const rDevAsk = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'device', text: 'Leggi foto', attachments: photo }),
    activeConvId: null,
    deps: mDevAsk.deps,
  });
  assert.equal(rDevAsk.status, 'needs_confirmation');
  assert.equal(rDevAsk.decision.code, 'device_no_vision_confirm_server');
  assert.equal(rDevAsk.decision.proposedTarget, 'server');
  assert.deepEqual(mDevAsk.calls, []);

  // Solo dispositivo con foto + server offline -> bloccato (mai risposta finta come se avesse visto la foto).
  const mDevOff = makeMockDeps();
  const rDevOff = await executeChatRoutePlan({
    input: makeBaseInput({
      preference: 'device',
      text: 'Leggi foto',
      attachments: photo,
      serverOnline: false,
      engineOnline: false,
    }),
    activeConvId: null,
    deps: mDevOff.deps,
  });
  assert.equal(rDevOff.status, 'blocked');
  assert.equal(rDevOff.decision.code, 'device_no_vision_blocked');
  assert.deepEqual(mDevOff.calls, []);
});

test('OL-10: Documento allegato (Ibrido -> PC; Solo dispositivo -> incluso nel prompt locale senza rete)', async () => {
  const doc = [{ kind: 'text' as const, name: 'note.txt', text_content: 'Contenuto importante del documento' }];

  const mHyb = makeMockDeps();
  const rHyb = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'Riassumi', attachments: doc }),
    activeConvId: 'conv-1',
    deps: mHyb.deps,
  });
  assert.equal(rHyb.status, 'executed_server');
  assert.equal(rHyb.decision.code, 'hybrid_server_document');
  assert.deepEqual(mHyb.calls, ['POST:/api/conversations/conv-1/chat:len=8']);

  const mDev = makeMockDeps();
  const rDev = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'device', text: 'Riassumi', attachments: doc }),
    activeConvId: null,
    deps: mDev.deps,
  });
  assert.equal(rDev.status, 'executed_device');
  assert.equal(rDev.decision.code, 'device_document_local');
  assert.equal(rDev.decision.networkScope, 'none');
  const expectedPrompt = buildLocalUserPrompt('Riassumi', doc);
  assert.ok(expectedPrompt.includes('Contenuto importante del documento'));
  assert.deepEqual(mDev.calls, [`LOCAL_WEBLLM:len=${expectedPrompt.length}:web=no`]);
});

test('OL-10: Dispositivo senza WebGPU (Ibrido -> PC; Solo dispositivo -> conferma verso PC o blocco se PC offline)', async () => {
  const dHyb = decideChatRoute(makeBaseInput({ preference: 'hybrid', webgpuSupported: false }));
  assert.equal(dHyb.target, 'server');
  assert.equal(dHyb.code, 'hybrid_server_no_webgpu');

  const mAsk = makeMockDeps();
  const rAsk = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'device', webgpuSupported: false }),
    activeConvId: null,
    deps: mAsk.deps,
  });
  assert.equal(rAsk.status, 'needs_confirmation');
  assert.equal(rAsk.decision.code, 'device_no_webgpu_confirm_server');
  assert.deepEqual(mAsk.calls, []);

  const dOff = decideChatRoute(
    makeBaseInput({ preference: 'device', webgpuSupported: false, serverOnline: false, engineOnline: false }),
  );
  assert.equal(dOff.target, 'blocked');
  assert.equal(dOff.code, 'device_no_webgpu_blocked');
});

test('OL-10: Server irraggiungibile (Solo PC -> chiede conferma per fallback Telefono; Ibrido -> Telefono senza rete)', async () => {
  // Solo PC con server offline -> chiede conferma prima di spostare sul telefono.
  const mSrv = makeMockDeps();
  const rSrv = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'server', serverOnline: false, engineOnline: false }),
    activeConvId: null,
    deps: mSrv.deps,
  });
  assert.equal(rSrv.status, 'needs_confirmation');
  assert.equal(rSrv.decision.code, 'server_unreachable_confirm_device');
  assert.equal(rSrv.decision.proposedTarget, 'device');
  assert.deepEqual(mSrv.calls, []);

  // Ibrido con server offline e WebGPU ok -> Telefono senza chiamate server.
  const mHyb = makeMockDeps();
  const rHyb = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'a'.repeat(300), serverOnline: false, engineOnline: false }),
    activeConvId: null,
    deps: mHyb.deps,
  });
  assert.equal(rHyb.status, 'executed_device');
  assert.equal(rHyb.decision.code, 'hybrid_device_server_offline');
  assert.equal(rHyb.decision.networkScope, 'none');
  assert.deepEqual(mHyb.calls, ['LOCAL_WEBLLM:len=300:web=no']);
});

test('OL-10: Web attivo in Solo dispositivo chiede conferma prima di chiamare /api/search; Solo locale fa 0 chiamate esterne', async () => {
  // Solo dispositivo + webSearch ON senza conferma -> 0 chiamate di rete!
  const mAsk = makeMockDeps();
  const rAsk = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'device', text: 'meteo oggi', webSearch: true }),
    activeConvId: null,
    deps: mAsk.deps,
  });
  assert.equal(rAsk.status, 'needs_confirmation');
  assert.equal(rAsk.decision.code, 'device_requires_web_confirm');
  assert.equal(rAsk.decision.networkScope, 'server_and_web');
  assert.deepEqual(mAsk.calls, []);

  // Dopo conferma esplicita -> chiama /api/search + WebLLM locale (nessun /api/conversations).
  const mConf = makeMockDeps();
  const rConf = await executeChatRoutePlan({
    input: makeBaseInput({
      preference: 'device',
      text: 'meteo oggi',
      webSearch: true,
      confirmedDestinationChange: true,
    }),
    activeConvId: null,
    deps: mConf.deps,
  });
  assert.equal(rConf.status, 'executed_device');
  assert.equal(rConf.decision.code, 'device_with_confirmed_web');
  assert.deepEqual(mConf.calls, ['GET:/api/search?q=meteo oggi', 'LOCAL_WEBLLM:len=10:web=yes']);

  // Modalita' solo locale (device + webSearch OFF) -> ZERO chiamate di rete.
  const mPure = makeMockDeps();
  const rPure = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'device', text: 'Ciao offline', webSearch: false }),
    activeConvId: null,
    deps: mPure.deps,
  });
  assert.equal(rPure.status, 'executed_device');
  assert.equal(rPure.decision.code, 'device_local_only');
  assert.equal(rPure.decision.networkScope, 'none');
  assert.deepEqual(mPure.calls, ['LOCAL_WEBLLM:len=12:web=no']);

  // Ibrido con web attivo -> PC Server + Web.
  const mHybWeb = makeMockDeps();
  const rHybWeb = await executeChatRoutePlan({
    input: makeBaseInput({ preference: 'hybrid', text: 'notizie', webSearch: true }),
    activeConvId: 'conv-1',
    deps: mHybWeb.deps,
  });
  assert.equal(rHybWeb.status, 'executed_server');
  assert.equal(rHybWeb.decision.code, 'hybrid_server_web');
  assert.equal(rHybWeb.decision.networkScope, 'server_and_web');
  assert.deepEqual(mHybWeb.calls, ['POST:/api/conversations/conv-1/chat:len=7']);
});
