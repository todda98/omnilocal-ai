import { useCallback, useEffect, useRef, useState } from 'react';
import type { AgentInteraction, AgentMessage, AgentRun, AgentRuntimeConfig, CustomAgent } from '../types';
import type { ApiUrlResolver } from '../lib/api';
import { ensureNotificationPermission } from '../lib/notifications';
import { stripMarkdownForSpeech, unlockSharedAudioSync } from '../lib/ttsPlayer';
import { pickLang } from '../lib/i18n';

export interface AgentFormState {
  name: string;
  purpose: string;
  tasks: string;
  schedule: 'off' | 'daily' | 'weekly';
  schedule_time: string;
  schedule_day: number;
  access_level: 'sandbox' | 'standard' | 'full';
  voice: string;
  runtime: AgentRuntimeConfig;
}

export interface AgentVoiceOption {
  id: string;
  name: string;
  label?: string;
  engine?: string;
  downloaded?: boolean;
}

export const EMPTY_AGENT_FORM: AgentFormState = {
  name: '',
  purpose: '',
  tasks: '',
  schedule: 'off',
  schedule_time: '08:00',
  schedule_day: 1,
  access_level: 'standard',
  voice: '',
  runtime: { execution_mode: 'auto', runtime_model: '', cli_preset: 'agy', cli_command: '' },
};

export function useAgents(getApi: ApiUrlResolver, onUnreadChange?: () => void) {
  const [agents, setAgents] = useState<CustomAgent[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [error, setError] = useState('');
  // Fase 6b: chat personale per agente
  const [chatAgentId, setChatAgentId] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<AgentMessage[]>([]);
  const [chatSending, setChatSending] = useState(false);
  // Fase 6c: consultazioni tra agenti
  const [interactions, setInteractions] = useState<AgentInteraction[]>([]);
  // Catalogo voci + riproduzione messaggi vocali dell'agente
  const [voiceOptions, setVoiceOptions] = useState<AgentVoiceOption[]>([]);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const fetchAgents = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(getApi('/api/agents'));
      if (res.ok) setAgents(await res.json());
    } catch (e) {
      console.error('Errore fetch agenti:', e);
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  const fetchRuns = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/agents/runs?limit=50'));
      if (res.ok) setRuns(await res.json());
    } catch (e) {
      console.error('Errore fetch run agenti:', e);
    }
  }, [getApi]);

  const fetchInteractions = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/agents/interactions?limit=50'));
      if (res.ok) setInteractions(await res.json());
    } catch (e) {
      console.error('Errore fetch interazioni agenti:', e);
    }
  }, [getApi]);

  const fetchVoices = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/voice/voices'));
      if (res.ok) {
        const d = await res.json();
        if (d?.voices?.length) setVoiceOptions(d.voices);
      }
    } catch {
      // catalogo non critico: il select resta vuoto
    }
  }, [getApi]);

  useEffect(() => {
    void fetchAgents();
    void fetchRuns();
    void fetchInteractions();
    void fetchVoices();
  }, [fetchAgents, fetchRuns, fetchInteractions, fetchVoices]);

  // Riproduce un messaggio dell'agente con la sua voce TTS (/api/voice/tts).
  const speakMessage = useCallback(
    async (msg: AgentMessage) => {
      const agent = agents.find(a => a.id === msg.agent_id);
      const voice = agent?.voice || '';
      const text = stripMarkdownForSpeech(msg.content || '').trim();
      if (!text) return;
      unlockSharedAudioSync();
      if (speakingMsgId === msg.id) {
        audioRef.current?.pause();
        audioRef.current = null;
        setSpeakingMsgId(null);
        return;
      }
      setSpeakingMsgId(msg.id);
      try {
        const res = await fetch(getApi('/api/voice/tts'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            text: text.slice(0, 2500),
            voice: voice || undefined,
            local_only: Boolean(agent?.local_only),
          }),
        });
        if (!res.ok) {
          setError(pickLang('Sintesi vocale non disponibile', 'Text-to-speech unavailable'));
          setSpeakingMsgId(null);
          return;
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => {
          URL.revokeObjectURL(url);
          setSpeakingMsgId(null);
          audioRef.current = null;
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          setSpeakingMsgId(null);
        };
        await audio.play();
      } catch (e) {
        console.error('Errore riproduzione voce agente:', e);
        setSpeakingMsgId(null);
      }
    },
    [agents, getApi, speakingMsgId],
  );

  const saveAgent = async (form: AgentFormState, editingId: string | null): Promise<boolean> => {
    setError('');
    const tasks = form.tasks
      .split('\n')
      .map(t => t.trim())
      .filter(Boolean);
    const body = {
      name: form.name.trim(),
      purpose: form.purpose.trim(),
      tasks,
      schedule: form.schedule,
      schedule_time: form.schedule_time,
      schedule_day: form.schedule_day,
      access_level: form.access_level,
      voice: form.voice,
      runtime: form.runtime,
    };
    try {
      const res = await fetch(
        getApi(editingId ? `/api/agents/${editingId}` : '/api/agents'),
        {
          method: editingId ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        setError(typeof data?.detail === 'string' ? data.detail : pickLang('Salvataggio fallito', 'Save failed'));
        return false;
      }
      await fetchAgents();
      if (form.schedule !== 'off') {
        void ensureNotificationPermission();
      }
      return true;
    } catch (e) {
      console.error('Errore salvataggio agente:', e);
      setError(pickLang('Errore di rete', 'Network error'));
      return false;
    }
  };

  const toggleEnabled = async (agent: CustomAgent) => {
    try {
      const res = await fetch(getApi(`/api/agents/${agent.id}`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !agent.enabled }),
      });
      if (res.ok) await fetchAgents();
    } catch (e) {
      console.error('Errore toggle agente:', e);
    }
  };

  const deleteAgent = async (agentId: string) => {
    try {
      const res = await fetch(getApi(`/api/agents/${agentId}`), { method: 'DELETE' });
      if (res.ok) {
        setAgents(prev => prev.filter(a => a.id !== agentId));
        setRuns(prev => prev.filter(r => r.agent_id !== agentId));
        setInteractions(prev =>
          prev.filter(i => i.from_agent !== agentId && i.to_agent !== agentId),
        );
        setChatAgentId(prev => (prev === agentId ? null : prev));
      }
    } catch (e) {
      console.error('Errore eliminazione agente:', e);
    }
  };

  const runAgent = async (agentId: string) => {
    setRunningId(agentId);
    setError('');
    try {
      const res = await fetch(getApi(`/api/agents/${agentId}/run`), { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(typeof data?.detail === 'string' ? data.detail : pickLang('Esecuzione fallita', 'Execution failed'));
      } else if (data && data.ok === false) {
        setError(
          typeof data.output === 'string' && data.output.trim()
            ? data.output
            : typeof data.error === 'string' && data.error.trim()
              ? data.error
              : pickLang('Esecuzione fallita', 'Execution failed'),
        );
      }
      await fetchRuns();
      await fetchAgents();
      await fetchInteractions();
      onUnreadChange?.();
    } catch (e) {
      console.error('Errore esecuzione agente:', e);
      setError(pickLang('Errore di rete', 'Network error'));
    } finally {
      setRunningId(null);
    }
  };

  // --- Chat personale dell'agente (Fase 6b) -----------------------------------

  const openChat = useCallback(async (agentId: string) => {
    setChatAgentId(agentId);
    setChatMessages([]);
    setAgents(prev => prev.map(a => (a.id === agentId ? { ...a, unread_count: 0 } : a)));
    try {
      const res = await fetch(getApi(`/api/agents/${agentId}/messages?limit=200`));
      if (res.ok) setChatMessages(await res.json());
      onUnreadChange?.();
    } catch (e) {
      console.error('Errore fetch chat agente:', e);
    }
  }, [getApi, onUnreadChange]);

  const closeChat = useCallback(() => {
    setChatAgentId(null);
    setChatMessages([]);
  }, []);

  const sendChat = async (text: string): Promise<boolean> => {
    if (!chatAgentId || !text.trim() || chatSending) return false;
    const optimistic: AgentMessage = {
      id: `tmp-${Date.now()}`,
      agent_id: chatAgentId,
      role: 'user',
      content: text.trim(),
      created_at: new Date().toISOString(),
    };
    setChatMessages(prev => [...prev, optimistic]);
    setChatSending(true);
    try {
      const res = await fetch(getApi(`/api/agents/${chatAgentId}/chat`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text.trim() }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data?.ok) {
        setError(typeof data?.detail === 'string' ? data.detail : pickLang('Invio messaggio fallito', 'Failed to send message'));
        setChatMessages(prev => prev.filter(m => m.id !== optimistic.id));
        return false;
      }
      setChatMessages(prev => [
        ...prev,
        {
          id: `rep-${Date.now()}`,
          agent_id: chatAgentId,
          role: 'assistant',
          content: String(data.reply || ''),
          created_at: new Date().toISOString(),
        },
      ]);
      void fetchInteractions();
      return true;
    } catch (e) {
      console.error('Errore invio chat agente:', e);
      setError(pickLang('Errore di rete', 'Network error'));
      setChatMessages(prev => prev.filter(m => m.id !== optimistic.id));
      return false;
    } finally {
      setChatSending(false);
    }
  };

  const clearChat = async () => {
    if (!chatAgentId) return;
    try {
      const res = await fetch(getApi(`/api/agents/${chatAgentId}/messages`), { method: 'DELETE' });
      if (res.ok) setChatMessages([]);
    } catch (e) {
      console.error('Errore svuotamento chat agente:', e);
    }
  };

  const deleteRun = async (runId: string) => {
    try {
      const res = await fetch(getApi(`/api/agents/runs/${runId}`), { method: 'DELETE' });
      if (res.ok) {
        setRuns(prev => prev.filter(r => r.id !== runId));
      }
    } catch (e) {
      console.error('Errore eliminazione esecuzione:', e);
    }
  };

  const clearRuns = async () => {
    try {
      const res = await fetch(getApi('/api/agents/runs'), { method: 'DELETE' });
      if (res.ok) {
        setRuns([]);
      }
    } catch (e) {
      console.error('Errore svuotamento storico esecuzioni:', e);
    }
  };

  return {
    agents,
    runs,
    loading,
    runningId,
    error,
    setError,
    fetchAgents,
    fetchRuns,
    saveAgent,
    toggleEnabled,
    deleteAgent,
    runAgent,
    chatAgentId,
    chatMessages,
    chatSending,
    openChat,
    closeChat,
    sendChat,
    clearChat,
    deleteRun,
    clearRuns,
    interactions,
    fetchInteractions,
    voiceOptions,
    fetchVoices,
    speakingMsgId,
    speakMessage,
  };
}