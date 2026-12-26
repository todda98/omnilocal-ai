import type { Conversation, Message } from '../types';

export type ApiUrlResolver = (path: string) => string;

export interface ChatRequestPayload {
  message: string;
  model: string;
  web_search: boolean;
  agent_mode: boolean;
  agent_access_level: 'sandbox' | 'standard' | 'full';
  pc_control?: boolean;
  reasoning_effort: string;
  voice_mode: boolean;
  persona?: string;
  context_snapshot?: string;
  attachments?: Array<{
    name: string;
    kind: string;
    mime?: string;
    text_content?: string;
    data_url?: string;
  }>;
}

/**
 * Helper tipizzato per chiamate JSON standard verso il backend OmniLocal.
 */
export async function apiJson<T>(
  getApi: ApiUrlResolver,
  path: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(getApi(path), init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignora payload non JSON
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

/**
 * Crea una nuova conversazione sul backend con modello iniziale esplicito.
 */
export async function createConversationApi(
  getApi: ApiUrlResolver,
  model: string,
  title = 'Nuova Chat',
): Promise<Conversation> {
  return apiJson<Conversation>(getApi, '/api/conversations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, model }),
  });
}

/**
 * Carica il dettaglio (messaggi + metadati) di una conversazione esistente.
 */
export async function fetchConversationDetailApi(
  getApi: ApiUrlResolver,
  conversationId: string,
): Promise<{ id: string; model?: string; messages?: Message[] }> {
  return apiJson(getApi, `/api/conversations/${conversationId}`);
}

/**
 * Apre lo stream SSE di chat per una conversazione.
 */
export function openChatStreamApi(
  getApi: ApiUrlResolver,
  conversationId: string,
  payload: ChatRequestPayload,
  signal?: AbortSignal,
): Promise<Response> {
  return fetch(getApi(`/api/conversations/${conversationId}/chat`), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
}

/**
 * Inietta informazioni aggiuntive nel turno attivo di una conversazione (mid-turn steering / btw).
 */
export async function injectConversationContextApi(
  getApi: ApiUrlResolver,
  conversationId: string,
  message: string,
): Promise<{ ok: boolean; injected: boolean; pending?: number }> {
  return apiJson<{ ok: boolean; injected: boolean; pending?: number }>(
    getApi,
    `/api/conversations/${conversationId}/inject`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
    },
  );
}
