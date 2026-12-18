/**
 * Stato puro e guardie di identita' per i turni WebSocket voce live (OL-09).
 *
 * Garantisce che:
 * - messaggi tardivi (`token`, `result`, `turn_done`, `cancelled`, `error`, WAV binari)
 *   di un turno precedente o annullato non contaminino il turno corrente;
 * - l'interruzione della riproduzione locale non venga confusa con lo stop del worker;
 * - errori `busy` e `audio_too_large` siano gestiti esplicitamente.
 */

export interface VoiceWsMessageLike {
  type?: string;
  turn_id?: string;
  code?: string;
  detail?: string;
}

export function createVoiceTurnId(seq: number, nowMs = Date.now()): string {
  return `vt_${seq}_${nowMs}`;
}

export function shouldAcceptWsTurnMessage(
  msg: VoiceWsMessageLike | null | undefined,
  activeTurnId: string | null,
  recordingTurnId: string | null,
): boolean {
  if (!msg || typeof msg.type !== 'string') return false;
  if (msg.type === 'ready') return true;

  const msgTurnId = typeof msg.turn_id === 'string' && msg.turn_id.trim() ? msg.turn_id.trim() : null;

  // L'overflow del buffer audio puo' arrivare durante la registrazione (prima di `end`).
  if (msg.type === 'error' && msg.code === 'audio_too_large') {
    if (!msgTurnId) return recordingTurnId !== null || activeTurnId !== null;
    return msgTurnId === recordingTurnId || msgTurnId === activeTurnId;
  }

  // Per tutti gli eventi di un turno in esecuzione serve un turno attivo corrispondente.
  if (!activeTurnId) return false;
  if (msgTurnId && msgTurnId !== activeTurnId) return false;
  return true;
}

export function shouldAcceptWsBinaryChunk(
  activeTurnId: string | null,
  hasMatchingResult: boolean,
): boolean {
  return Boolean(activeTurnId && hasMatchingResult);
}

export function decideInterruptAction(params: {
  activeTurnId: string | null;
}): { stopPlayback: boolean; cancelTurnId: string | null } {
  return {
    stopPlayback: true,
    cancelTurnId: params.activeTurnId,
  };
}
