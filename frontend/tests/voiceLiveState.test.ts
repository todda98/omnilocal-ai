import assert from 'node:assert/strict';
import test from 'node:test';
import {
  createVoiceTurnId,
  decideInterruptAction,
  shouldAcceptWsBinaryChunk,
  shouldAcceptWsTurnMessage,
} from '../src/lib/voiceLiveState.ts';

test('OL-09: ignora token, result, turn_done e cancelled tardivi del turno A mentre e attivo B', () => {
  const activeB = 'vt_2_2000';
  assert.equal(shouldAcceptWsTurnMessage({ type: 'token', turn_id: 'vt_1_1000' }, activeB, null), false);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'result', turn_id: 'vt_1_1000' }, activeB, null), false);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'turn_done', turn_id: 'vt_1_1000' }, activeB, null), false);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'cancelled', turn_id: 'vt_1_1000' }, activeB, null), false);

  assert.equal(shouldAcceptWsTurnMessage({ type: 'token', turn_id: activeB }, activeB, null), true);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'result', turn_id: activeB }, activeB, null), true);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'turn_done', turn_id: activeB }, activeB, null), true);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'busy', turn_id: activeB }, activeB, null), true);
});

test('OL-09: ignora eventi di turno quando nessun turno WS e attivo, ma accetta audio_too_large durante la registrazione', () => {
  assert.equal(shouldAcceptWsTurnMessage({ type: 'token', turn_id: 'vt_1_1000' }, null, 'vt_2_2000'), false);
  assert.equal(shouldAcceptWsTurnMessage({ type: 'cancelled', turn_id: 'vt_1_1000' }, null, 'vt_2_2000'), false);
  assert.equal(
    shouldAcceptWsTurnMessage(
      { type: 'error', code: 'audio_too_large', turn_id: 'vt_2_2000' },
      null,
      'vt_2_2000',
    ),
    true,
  );
  assert.equal(
    shouldAcceptWsTurnMessage(
      { type: 'error', code: 'audio_too_large', turn_id: 'vt_1_1000' },
      null,
      'vt_2_2000',
    ),
    false,
  );
});

test('OL-09: accetta chunk binari WAV solo se esiste un result del turno attivo', () => {
  assert.equal(shouldAcceptWsBinaryChunk(null, false), false);
  assert.equal(shouldAcceptWsBinaryChunk('vt_2_2000', false), false);
  assert.equal(shouldAcceptWsBinaryChunk('vt_2_2000', true), true);
});

test('OL-09: distingue interruzione della sola riproduzione dallo stop del worker remoto', () => {
  const onlyPlayback = decideInterruptAction({ activeTurnId: null });
  assert.deepEqual(onlyPlayback, { stopPlayback: true, cancelTurnId: null });

  const workerRunning = decideInterruptAction({ activeTurnId: createVoiceTurnId(3, 3000) });
  assert.deepEqual(workerRunning, { stopPlayback: true, cancelTurnId: 'vt_3_3000' });
});
