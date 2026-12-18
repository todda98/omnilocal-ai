import type { MediaJobStatus } from '../types';

export const ACTIVE_GPU_JOB_STATUSES = [
  'swapping_vram',
  'downloading',
  'loading_model',
  'generating',
] as const;

export function isMediaJobGpuActive(status: MediaJobStatus['status'] | string | undefined): boolean {
  return (ACTIVE_GPU_JOB_STATUSES as readonly string[]).includes(status || '');
}

export function isMediaJobBusyUi(status: MediaJobStatus['status'] | string | undefined): boolean {
  return status === 'submitting' || status === 'cancelling' || isMediaJobGpuActive(status);
}

export type GenerateOutcome =
  | { kind: 'accepted'; job: MediaJobStatus; jobId: string | null }
  | { kind: 'busy'; message: string; activeJob: MediaJobStatus | null }
  | { kind: 'error'; message: string };

export function parseGenerateResponse(
  httpOk: boolean,
  httpStatus: number,
  payload: any,
): GenerateOutcome {
  const isObj = payload !== null && typeof payload === 'object';
  const rawError = isObj
    ? String(payload.error || payload.detail || payload.message || '').trim()
    : '';
  const candidateJob: MediaJobStatus | null =
    isObj && payload.job && typeof payload.job === 'object' ? (payload.job as MediaJobStatus) : null;

  // HTTP 409 oppure HTTP 200 con success: false -> motore occupato o richiesta rifiutata a livello applicativo.
  if (httpStatus === 409) {
    return {
      kind: 'busy',
      message: rawError || 'Un altro lavoro è già in corso sulla GPU.',
      activeJob: candidateJob,
    };
  }

  if (!httpOk) {
    return {
      kind: 'error',
      message: rawError || `Errore server (HTTP ${httpStatus}) durante la richiesta di generazione.`,
    };
  }

  if (!isObj || payload.success !== true) {
    const looksBusy =
      (candidateJob && isMediaJobGpuActive(candidateJob.status)) ||
      /gi[aà] in corso|occupat|busy/i.test(rawError);
    if (looksBusy) {
      return {
        kind: 'busy',
        message: rawError || 'Un altro lavoro è già in corso sulla GPU.',
        activeJob: candidateJob,
      };
    }
    return {
      kind: 'error',
      message: rawError || 'Il server non ha confermato l’avvio della generazione.',
    };
  }

  const jobId =
    (typeof payload.job_id === 'string' && payload.job_id) ||
    (candidateJob && typeof candidateJob.job_id === 'string' && candidateJob.job_id) ||
    null;

  if (!candidateJob || typeof candidateJob.status !== 'string') {
    return {
      kind: 'error',
      message: 'Risposta del server incompleta: nessuno stato del lavoro confermato.',
    };
  }

  const confirmedJob: MediaJobStatus = {
    ...candidateJob,
    job_id: jobId ?? candidateJob.job_id ?? null,
    progress_pct: typeof candidateJob.progress_pct === 'number' ? candidateJob.progress_pct : 0,
    message: typeof candidateJob.message === 'string' ? candidateJob.message : '',
  };

  return { kind: 'accepted', job: confirmedJob, jobId };
}

export type CancelOutcome =
  | { kind: 'cancelled'; job: MediaJobStatus }
  | { kind: 'error'; message: string };

export function parseCancelResponse(
  httpOk: boolean,
  httpStatus: number,
  payload: any,
): CancelOutcome {
  const isObj = payload !== null && typeof payload === 'object';
  const rawError = isObj
    ? String(payload.error || payload.detail || '').trim()
    : '';

  if (!httpOk) {
    return {
      kind: 'error',
      message: rawError || `Impossibile annullare il lavoro (HTTP ${httpStatus}).`,
    };
  }

  if (!isObj || payload.success !== true) {
    return {
      kind: 'error',
      message: rawError || 'Il server non ha confermato l’annullamento.',
    };
  }

  const cancelledJob: MediaJobStatus =
    payload.cancelled_job && typeof payload.cancelled_job === 'object'
      ? (payload.cancelled_job as MediaJobStatus)
      : {
          job_id: typeof payload.job_id === 'string' ? payload.job_id : null,
          status: 'cancelled',
          progress_pct: 0,
          message:
            (payload.job && typeof payload.job.message === 'string' && payload.job.message) ||
            'Operazione annullata.',
        };

  return { kind: 'cancelled', job: cancelledJob };
}

export interface PollGuardInput {
  reqSeq: number;
  latestAppliedSeq: number;
  reqEpoch: number;
  currentEpoch: number;
  trackedJobId: string | null;
  incomingJob: MediaJobStatus | null | undefined;
  adoptActive?: boolean;
}

/**
 * Decide se applicare una risposta di polling:
 * - scarta risposte di un server precedente (epoch cambiato)
 * - scarta risposte fuori ordine piu' vecchie dell'ultima applicata (reqSeq < latestAppliedSeq)
 * - se stiamo tracciando uno specifico job_id, scarta risposte tardive appartenenti a un job_id diverso
 *   (a meno che l'utente non abbia chiesto esplicitamente "Vedi lavoro attivo").
 */
export function shouldAcceptPollResponse(input: PollGuardInput): boolean {
  if (!input.incomingJob || typeof input.incomingJob.status !== 'string') {
    return false;
  }
  if (input.reqEpoch !== input.currentEpoch) {
    return false;
  }
  if (input.reqSeq < input.latestAppliedSeq) {
    return false;
  }
  if (
    !input.adoptActive &&
    input.trackedJobId &&
    input.incomingJob.job_id &&
    input.incomingJob.job_id !== input.trackedJobId
  ) {
    return false;
  }
  return true;
}

export function getJobNotificationKey(job: MediaJobStatus): string | null {
  if (job.job_id) return `job:${job.job_id}`;
  if (job.result?.id !== undefined && job.result?.id !== null) return `res:${String(job.result.id)}`;
  if (job.result?.filename) return `file:${job.result.filename}`;
  return null;
}

export function shouldNotifyJobCompletion(
  job: MediaJobStatus,
  notifiedKeys: Set<string>,
): boolean {
  if (job.status !== 'done') return false;
  const key = getJobNotificationKey(job);
  if (!key) return false;
  if (notifiedKeys.has(key)) return false;
  notifiedKeys.add(key);
  if (notifiedKeys.size > 50) {
    const first = notifiedKeys.values().next().value;
    if (first !== undefined) notifiedKeys.delete(first);
  }
  return true;
}
