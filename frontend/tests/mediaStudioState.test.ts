import assert from 'node:assert/strict';
import test from 'node:test';
import {
  parseCancelResponse,
  parseGenerateResponse,
  shouldAcceptPollResponse,
  shouldNotifyJobCompletion,
} from '../src/lib/mediaStudioState.ts';

test('OL-07: HTTP 200 con success:false (motore occupato) restituisce busy, non accepted', () => {
  const activeJob = {
    job_id: 'img_active1',
    status: 'generating',
    progress_pct: 42,
    message: 'Generazione in corso...',
  };
  const out = parseGenerateResponse(true, 200, {
    success: false,
    error: "Un'altra generazione o download è già in corso.",
    job: activeJob,
  });
  assert.equal(out.kind, 'busy');
  if (out.kind === 'busy') {
    assert.equal(out.activeJob?.job_id, 'img_active1');
  }
});

test('OL-07: HTTP 409 restituisce busy con riferimento al lavoro attivo', () => {
  const out = parseGenerateResponse(false, 409, {
    detail: 'Motore media occupato',
    job: { job_id: 'img_busy2', status: 'loading_model', progress_pct: 20, message: 'Caricamento' },
  });
  assert.equal(out.kind, 'busy');
  if (out.kind === 'busy') {
    assert.equal(out.activeJob?.job_id, 'img_busy2');
  }
});

test('OL-07: HTTP 500 o payload mancante (rete/server rotto) restituisce error, nessuna conferma falsa', () => {
  const out500 = parseGenerateResponse(false, 500, { detail: 'Internal Server Error' });
  assert.equal(out500.kind, 'error');

  const outNull = parseGenerateResponse(true, 200, null);
  assert.equal(outNull.kind, 'error');

  const outIncomplete = parseGenerateResponse(true, 200, { success: true });
  assert.equal(outIncomplete.kind, 'error');
});

test('OL-07: HTTP 200 con success:true e job confermato restituisce accepted con jobId', () => {
  const out = parseGenerateResponse(true, 200, {
    success: true,
    job_id: 'img_ok123',
    job: { job_id: 'img_ok123', status: 'swapping_vram', progress_pct: 5, message: 'Avvio' },
  });
  assert.equal(out.kind, 'accepted');
  if (out.kind === 'accepted') {
    assert.equal(out.jobId, 'img_ok123');
    assert.equal(out.job.status, 'swapping_vram');
  }
});

test('OL-07: annullamento controlla sia HTTP sia success applicativo', () => {
  const err500 = parseCancelResponse(false, 500, { detail: 'Errore' });
  assert.equal(err500.kind, 'error');

  const neg200 = parseCancelResponse(true, 200, { success: false, error: 'Job gia terminato' });
  assert.equal(neg200.kind, 'error');

  const ok = parseCancelResponse(true, 200, {
    success: true,
    job_id: 'img_ok123',
    cancelled_job: { job_id: 'img_ok123', status: 'cancelled', progress_pct: 0, message: 'Annullato' },
  });
  assert.equal(ok.kind, 'cancelled');
  if (ok.kind === 'cancelled') {
    assert.equal(ok.job.status, 'cancelled');
  }
});

test('OL-07: risposte fuori ordine, di server precedente o di job precedente vengono ignorate', () => {
  const jobA = { job_id: 'img_A', status: 'generating' as const, progress_pct: 30, message: 'A' };
  const jobB = { job_id: 'img_B', status: 'generating' as const, progress_pct: 60, message: 'B' };

  // Risposta fuori ordine (seq piu' vecchia) -> ignorata
  assert.equal(
    shouldAcceptPollResponse({
      reqSeq: 3,
      latestAppliedSeq: 5,
      reqEpoch: 1,
      currentEpoch: 1,
      trackedJobId: 'img_B',
      incomingJob: jobB,
    }),
    false,
  );

  // Risposta di un server precedente (epoch cambiato) -> ignorata
  assert.equal(
    shouldAcceptPollResponse({
      reqSeq: 6,
      latestAppliedSeq: 5,
      reqEpoch: 1,
      currentEpoch: 2,
      trackedJobId: 'img_B',
      incomingJob: jobB,
    }),
    false,
  );

  // Risposta tardiva di job A mentre seguiamo job B -> ignorata
  assert.equal(
    shouldAcceptPollResponse({
      reqSeq: 6,
      latestAppliedSeq: 5,
      reqEpoch: 2,
      currentEpoch: 2,
      trackedJobId: 'img_B',
      incomingJob: jobA,
    }),
    false,
  );

  // Con adoptActive ("Vedi lavoro attivo") -> accettata
  assert.equal(
    shouldAcceptPollResponse({
      reqSeq: 7,
      latestAppliedSeq: 5,
      reqEpoch: 2,
      currentEpoch: 2,
      trackedJobId: 'img_B',
      incomingJob: jobA,
      adoptActive: true,
    }),
    true,
  );
});

test('OL-07: notifiche associate al job_id senza duplicati quando si riapre Studio', () => {
  const notified = new Set<string>();
  const doneJob = {
    job_id: 'img_done_1',
    status: 'done' as const,
    progress_pct: 100,
    message: 'Fatto',
  };
  assert.equal(shouldNotifyJobCompletion(doneJob, notified), true);
  // Riaprendo Studio e ri-ricevendo status=done per lo stesso job_id -> nessuna notifica duplicata
  assert.equal(shouldNotifyJobCompletion(doneJob, notified), false);

  // Nuovo job_id completato -> notifica inviata una volta sola
  const doneJob2 = { ...doneJob, job_id: 'img_done_2' };
  assert.equal(shouldNotifyJobCompletion(doneJob2, notified), true);
  assert.equal(shouldNotifyJobCompletion(doneJob2, notified), false);
});
