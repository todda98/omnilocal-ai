/**
 * Decisione pura di instradamento chat Telefono / PC / Ibrido (OL-10).
 *
 * Considera esplicitamente:
 * - preferenza utente (`device` | `server` | `hybrid`)
 * - disponibilita' hardware/rete (WebGPU, server raggiungibile, motore LLM online)
 * - allegati (foto vs documenti di testo)
 * - strumenti (agent_mode, pc_control) e ricerca web (`web_search`)
 * - limiti del motore locale (visione assente su WebLLM testuale, soglia 180 caratteri in Ibrido)
 *
 * Nessun invio esterno o cambio di destinazione non autorizzato avviene senza conferma.
 */

export const HYBRID_LOCAL_CHAR_LIMIT = 180;
export const MAX_LOCAL_DOC_CHARS = 8000;

export type ComputePreference = 'server' | 'device' | 'hybrid';
export type RouteTarget = 'device' | 'server' | 'blocked';
export type NetworkScope = 'none' | 'lan_server' | 'server_and_web';

export interface RouteAttachmentLike {
  kind: 'image' | 'text' | 'binary';
  name?: string;
  text_content?: string;
}

export interface ChatRouteInput {
  preference: ComputePreference;
  text: string;
  attachments: ReadonlyArray<RouteAttachmentLike>;
  webSearch: boolean;
  agentMode: boolean;
  pcControl: boolean;
  webgpuSupported: boolean;
  deviceVisionSupported?: boolean;
  serverOnline: boolean;
  engineOnline: boolean;
  deviceName?: string;
  serverName?: string;
  /** True solo dopo conferma esplicita dell'utente per un cambio di destinazione/rete. */
  confirmedDestinationChange?: boolean;
}

export type ChatRouteCode =
  | 'device_local_only'
  | 'device_document_local'
  | 'device_with_confirmed_web'
  | 'device_requires_web_confirm'
  | 'device_no_vision_confirm_server'
  | 'device_no_vision_blocked'
  | 'device_no_webgpu_confirm_server'
  | 'device_no_webgpu_blocked'
  | 'device_tools_confirm_server'
  | 'device_tools_blocked'
  | 'server_preferred'
  | 'server_with_web'
  | 'server_unreachable_confirm_device'
  | 'server_unreachable_blocked'
  | 'hybrid_device_short_text'
  | 'hybrid_device_server_offline'
  | 'hybrid_server_long_text'
  | 'hybrid_server_vision'
  | 'hybrid_server_document'
  | 'hybrid_server_web'
  | 'hybrid_server_tools'
  | 'hybrid_server_no_webgpu'
  | 'hybrid_unavailable_blocked';

export interface ChatRouteDecision {
  target: RouteTarget;
  code: ChatRouteCode;
  badgeLabel: string;
  reason: string;
  networkScope: NetworkScope;
  allowWebContextFetch: boolean;
  usesServerApi: boolean;
  requiresConfirmation: boolean;
  proposedTarget?: 'server' | 'device';
}

export function decideChatRoute(input: ChatRouteInput): ChatRouteDecision {
  const deviceLabel = (input.deviceName || 'Telefono').trim();
  const serverLabel = (input.serverName || 'PC Server').trim();
  const trimmedText = (input.text || '').trim();
  const hasImage = input.attachments.some(a => a.kind === 'image');
  const hasDocument = input.attachments.some(a => a.kind === 'text' || a.kind === 'binary');
  const deviceCanSeeImages = Boolean(input.deviceVisionSupported);
  const serverReady = Boolean(input.serverOnline && input.engineOnline);
  const confirmed = Boolean(input.confirmedDestinationChange);

  // ── 1) Modalita' SOLO DISPOSITIVO (Telefono / WebGPU) ─────────────────────
  if (input.preference === 'device') {
    if (hasImage && !deviceCanSeeImages) {
      if (serverReady) {
        if (confirmed) {
          return {
            target: 'server',
            code: 'server_preferred',
            badgeLabel: `${serverLabel} · Visione`,
            reason: `Inviato a ${serverLabel} su tua conferma per analizzare la foto.`,
            networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
            allowWebContextFetch: false,
            usesServerApi: true,
            requiresConfirmation: false,
          };
        }
        return {
          target: 'blocked',
          code: 'device_no_vision_confirm_server',
          badgeLabel: 'Conferma richiesta · Visione',
          reason: `Il modello su ${deviceLabel} non può leggere immagini. Vuoi inviare questo messaggio a ${serverLabel}?`,
          networkScope: 'none',
          allowWebContextFetch: false,
          usesServerApi: false,
          requiresConfirmation: true,
          proposedTarget: 'server',
        };
      }
      return {
        target: 'blocked',
        code: 'device_no_vision_blocked',
        badgeLabel: 'Non supportato sul dispositivo',
        reason: `Il modello su ${deviceLabel} non può leggere foto e ${serverLabel} non è raggiungibile. Rimuovi l'immagine o collega il PC.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }

    if (!input.webgpuSupported) {
      if (serverReady) {
        if (confirmed) {
          return {
            target: 'server',
            code: 'server_preferred',
            badgeLabel: `${serverLabel} · Fallback confermato`,
            reason: `WebGPU non disponibile su ${deviceLabel}: invio a ${serverLabel} su tua conferma.`,
            networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
            allowWebContextFetch: false,
            usesServerApi: true,
            requiresConfirmation: false,
          };
        }
        return {
          target: 'blocked',
          code: 'device_no_webgpu_confirm_server',
          badgeLabel: 'Conferma richiesta · No WebGPU',
          reason: `${deviceLabel} non supporta WebGPU per l'inferenza locale. Vuoi inviare il messaggio a ${serverLabel}?`,
          networkScope: 'none',
          allowWebContextFetch: false,
          usesServerApi: false,
          requiresConfirmation: true,
          proposedTarget: 'server',
        };
      }
      return {
        target: 'blocked',
        code: 'device_no_webgpu_blocked',
        badgeLabel: 'WebGPU non disponibile',
        reason: `${deviceLabel} non supporta WebGPU e ${serverLabel} non è raggiungibile.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }

    if (input.pcControl) {
      if (serverReady) {
        if (confirmed) {
          return {
            target: 'server',
            code: 'server_preferred',
            badgeLabel: `${serverLabel} · Controllo PC`,
            reason: `Controllo PC eseguito su ${serverLabel} su tua conferma.`,
            networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
            allowWebContextFetch: false,
            usesServerApi: true,
            requiresConfirmation: false,
          };
        }
        return {
          target: 'blocked',
          code: 'device_tools_confirm_server',
          badgeLabel: 'Conferma richiesta · Controllo PC',
          reason: `Il Controllo PC richiede ${serverLabel}. Vuoi inviare questo messaggio al PC?`,
          networkScope: 'none',
          allowWebContextFetch: false,
          usesServerApi: false,
          requiresConfirmation: true,
          proposedTarget: 'server',
        };
      }
      return {
        target: 'blocked',
        code: 'device_tools_blocked',
        badgeLabel: 'PC non raggiungibile',
        reason: `Il Controllo PC richiede ${serverLabel}, che al momento non è raggiungibile.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }

    if (input.webSearch) {
      if (input.serverOnline) {
        if (!confirmed) {
          return {
            target: 'blocked',
            code: 'device_requires_web_confirm',
            badgeLabel: 'Conferma rete · Web attivo',
            reason: `La ricerca Web è attiva: anche in modalità ${deviceLabel} la query passerà da ${serverLabel} verso Internet. Confermi l'invio con ricerca Web?`,
            networkScope: 'server_and_web',
            allowWebContextFetch: false,
            usesServerApi: false,
            requiresConfirmation: true,
            proposedTarget: 'device',
          };
        }
        return {
          target: 'device',
          code: 'device_with_confirmed_web',
          badgeLabel: `${deviceLabel} + Web (via ${serverLabel})`,
          reason: `Inferenza su ${deviceLabel} con ricerca Web via ${serverLabel} confermata.`,
          networkScope: 'server_and_web',
          allowWebContextFetch: true,
          usesServerApi: false,
          requiresConfirmation: false,
        };
      }
      // Server offline con webSearch attivo: niente chiamate di rete, resta 100% locale.
      return {
        target: 'device',
        code: hasDocument ? 'device_document_local' : 'device_local_only',
        badgeLabel: `${deviceLabel} · Solo locale (Web offline)`,
        reason: `Elaborazione 100% su ${deviceLabel} senza rete (${serverLabel} non raggiungibile per la ricerca Web).`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }

    if (hasDocument) {
      return {
        target: 'device',
        code: 'device_document_local',
        badgeLabel: `${deviceLabel} · Solo locale (documento)`,
        reason: `Elaborazione 100% su ${deviceLabel} senza rete (estratto documento incluso nel contesto locale).`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }

    return {
      target: 'device',
      code: 'device_local_only',
      badgeLabel: `${deviceLabel} · Solo locale`,
      reason: `Elaborazione 100% su ${deviceLabel} via WebGPU, nessuna chiamata di rete.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  // ── 2) Modalita' SOLO PC / SERVER GPU ─────────────────────────────────────
  if (input.preference === 'server') {
    if (serverReady) {
      if (input.webSearch) {
        return {
          target: 'server',
          code: 'server_with_web',
          badgeLabel: `${serverLabel} + Web`,
          reason: `Elaborazione su ${serverLabel} con ricerca Web attiva.`,
          networkScope: 'server_and_web',
          allowWebContextFetch: false,
          usesServerApi: true,
          requiresConfirmation: false,
        };
      }
      return {
        target: 'server',
        code: 'server_preferred',
        badgeLabel: `${serverLabel} · LAN`,
        reason: `Elaborazione su ${serverLabel} nella tua rete locale (nessun accesso Web).`,
        networkScope: 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }

    // Server irraggiungibile: non cambiare destinazione silenziosamente.
    if (input.webgpuSupported && !hasImage && !input.pcControl) {
      if (confirmed) {
        return {
          target: 'device',
          code: hasDocument ? 'device_document_local' : 'device_local_only',
          badgeLabel: `${deviceLabel} · Fallback confermato`,
          reason: `${serverLabel} irraggiungibile: elaborazione 100% su ${deviceLabel} su tua conferma.`,
          networkScope: 'none',
          allowWebContextFetch: false,
          usesServerApi: false,
          requiresConfirmation: false,
        };
      }
      return {
        target: 'blocked',
        code: 'server_unreachable_confirm_device',
        badgeLabel: `${serverLabel} irraggiungibile`,
        reason: `${serverLabel} non è raggiungibile. Vuoi elaborare il messaggio in locale su ${deviceLabel}?`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: true,
        proposedTarget: 'device',
      };
    }

    return {
      target: 'blocked',
      code: 'server_unreachable_blocked',
      badgeLabel: `${serverLabel} irraggiungibile`,
      reason: hasImage
        ? `${serverLabel} non è raggiungibile e il modello su ${deviceLabel} non supporta la lettura di immagini.`
        : `${serverLabel} non è raggiungibile e non è disponibile un fallback locale compatibile su ${deviceLabel}.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  // ── 3) Modalita' IBRIDO (Telefono + PC) ───────────────────────────────────
  if (hasImage && !deviceCanSeeImages) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_vision',
        badgeLabel: `${serverLabel} · Visione`,
        reason: `Instradato a ${serverLabel} perché contiene una foto non leggibile dal modello locale.`,
        networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'device_no_vision_blocked',
      badgeLabel: 'Visione non disponibile',
      reason: `Il modello su ${deviceLabel} non può leggere foto e ${serverLabel} non è raggiungibile.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (input.pcControl) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_tools',
        badgeLabel: `${serverLabel} · Controllo PC`,
        reason: `Instradato a ${serverLabel} perché il Controllo PC richiede il server.`,
        networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'device_tools_blocked',
      badgeLabel: 'Controllo PC non disponibile',
      reason: `Il Controllo PC richiede ${serverLabel}, che non è raggiungibile.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (hasDocument) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_document',
        badgeLabel: `${serverLabel} · Documento`,
        reason: `Instradato a ${serverLabel} per analizzare il documento allegato.`,
        networkScope: input.webSearch ? 'server_and_web' : 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    if (input.webgpuSupported) {
      return {
        target: 'device',
        code: 'hybrid_device_server_offline',
        badgeLabel: `${deviceLabel} · PC offline`,
        reason: `${serverLabel} non raggiungibile: elaborazione locale del documento su ${deviceLabel}.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'hybrid_unavailable_blocked',
      badgeLabel: 'Nessun motore disponibile',
      reason: `${serverLabel} non è raggiungibile e ${deviceLabel} non supporta WebGPU.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (input.webSearch) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_web',
        badgeLabel: `${serverLabel} + Web`,
        reason: `Instradato a ${serverLabel} perché la ricerca Web è attiva.`,
        networkScope: 'server_and_web',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    if (input.webgpuSupported) {
      return {
        target: 'device',
        code: 'hybrid_device_server_offline',
        badgeLabel: `${deviceLabel} · Solo locale (PC offline)`,
        reason: `${serverLabel} non raggiungibile: risposta locale su ${deviceLabel} senza ricerca Web.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'hybrid_unavailable_blocked',
      badgeLabel: 'Nessun motore disponibile',
      reason: `${serverLabel} non è raggiungibile e ${deviceLabel} non supporta WebGPU.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (input.agentMode) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_tools',
        badgeLabel: `${serverLabel} · Strumenti`,
        reason: `Instradato a ${serverLabel} perché gli strumenti agente sono attivi.`,
        networkScope: 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    if (input.webgpuSupported) {
      return {
        target: 'device',
        code: 'hybrid_device_server_offline',
        badgeLabel: `${deviceLabel} · PC offline`,
        reason: `${serverLabel} non raggiungibile: risposta locale su ${deviceLabel} senza strumenti server.`,
        networkScope: 'none',
        allowWebContextFetch: false,
        usesServerApi: false,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'hybrid_unavailable_blocked',
      badgeLabel: 'Nessun motore disponibile',
      reason: `${serverLabel} non è raggiungibile e ${deviceLabel} non supporta WebGPU.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (!input.webgpuSupported) {
    if (serverReady) {
      return {
        target: 'server',
        code: 'hybrid_server_no_webgpu',
        badgeLabel: `${serverLabel} · No WebGPU`,
        reason: `Instradato a ${serverLabel} perché ${deviceLabel} non supporta WebGPU.`,
        networkScope: 'lan_server',
        allowWebContextFetch: false,
        usesServerApi: true,
        requiresConfirmation: false,
      };
    }
    return {
      target: 'blocked',
      code: 'hybrid_unavailable_blocked',
      badgeLabel: 'Nessun motore disponibile',
      reason: `${serverLabel} non è raggiungibile e ${deviceLabel} non supporta WebGPU.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (!serverReady) {
    return {
      target: 'device',
      code: 'hybrid_device_server_offline',
      badgeLabel: `${deviceLabel} · PC offline`,
      reason: `${serverLabel} non raggiungibile: elaborazione 100% su ${deviceLabel} via WebGPU.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  if (trimmedText.length < HYBRID_LOCAL_CHAR_LIMIT) {
    return {
      target: 'device',
      code: 'hybrid_device_short_text',
      badgeLabel: `${deviceLabel} · Messaggio breve`,
      reason: `Messaggio breve (< ${HYBRID_LOCAL_CHAR_LIMIT} caratteri) senza allegati/web: elaborato localmente su ${deviceLabel}.`,
      networkScope: 'none',
      allowWebContextFetch: false,
      usesServerApi: false,
      requiresConfirmation: false,
    };
  }

  return {
    target: 'server',
    code: 'hybrid_server_long_text',
    badgeLabel: `${serverLabel} · Messaggio lungo`,
    reason: `Messaggio di ${trimmedText.length} caratteri (>= ${HYBRID_LOCAL_CHAR_LIMIT}): instradato a ${serverLabel}.`,
    networkScope: 'lan_server',
    allowWebContextFetch: false,
    usesServerApi: true,
    requiresConfirmation: false,
  };
}

/**
 * Costruisce il testo utente per l'esecuzione locale includendo eventuali
 * allegati testuali (documenti) entro un limite sicuro.
 */
export function buildLocalUserPrompt(
  text: string,
  attachments: ReadonlyArray<RouteAttachmentLike>,
  maxDocChars = MAX_LOCAL_DOC_CHARS,
): string {
  const docs = attachments.filter(a => a.kind === 'text' && (a.text_content || '').trim());
  if (docs.length === 0) return text;
  const parts = docs.map(d => {
    const content = (d.text_content || '').slice(0, maxDocChars);
    return `[Documento allegato: ${d.name || 'documento'}]\n${content}`;
  });
  return `${text}\n\n${parts.join('\n\n')}`;
}

export interface RoutedExecutionDeps {
  createConversation: () => Promise<string>;
  fetchWebContext: (query: string) => Promise<string>;
  runLocalLlm: (prompt: string, webContext: string) => Promise<string>;
  openServerStream: (convId: string, text: string) => Promise<void>;
}

export type RoutedExecutionResult =
  | { status: 'needs_confirmation'; decision: ChatRouteDecision }
  | { status: 'blocked'; decision: ChatRouteDecision }
  | { status: 'executed_device'; decision: ChatRouteDecision; output: string; convId: string }
  | { status: 'executed_server'; decision: ChatRouteDecision; convId: string };

/**
 * Esecutore testabile del piano di instradamento: verifica che nessuna chiamata
 * di rete non autorizzata venga mai effettuata (ne' /api/conversations, ne' /api/search,
 * ne' stream server).
 */
export async function executeChatRoutePlan(params: {
  input: ChatRouteInput;
  activeConvId: string | null;
  deps: RoutedExecutionDeps;
}): Promise<RoutedExecutionResult> {
  const { input, activeConvId, deps } = params;
  const decision = decideChatRoute(input);

  if (decision.target === 'blocked') {
    return decision.requiresConfirmation
      ? { status: 'needs_confirmation', decision }
      : { status: 'blocked', decision };
  }

  if (decision.target === 'device') {
    const convId = activeConvId || `local-conv-${Date.now()}`;
    const webCtx = decision.allowWebContextFetch ? await deps.fetchWebContext(input.text) : '';
    const localPrompt = buildLocalUserPrompt(input.text, input.attachments);
    const output = await deps.runLocalLlm(localPrompt, webCtx);
    return { status: 'executed_device', decision, output, convId };
  }

  const convId = activeConvId || (await deps.createConversation());
  await deps.openServerStream(convId, input.text);
  return { status: 'executed_server', decision, convId };
}
